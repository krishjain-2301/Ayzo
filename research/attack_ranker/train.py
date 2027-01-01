"""
Which order finds what works soonest, on an app the method has never seen?

    python train.py            needs PyTorch; uses the GPU when there is one

One app family is held out at a time. Everything is fitted on the others. The
score is the share of an app's hits found in the first quarter of its attacks.
"""

import collections
import json
import random
import re
import sys
import zlib
from pathlib import Path

import torch
from torch import nn

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "api"))
SEVERITY = {"critical": 4, "high": 3, "medium": 2, "low": 1}
BUCKETS, SEEDS, EPOCHS, SHUFFLES = 2048, 5, 150, 10
device = "cuda" if torch.cuda.is_available() else "cpu"


def hashed_words(text: str) -> torch.Tensor:
    words = re.findall(r"\w+|[^\w\s]", text.lower())[:400]
    vector = torch.zeros(BUCKETS)
    for token in words + [f"{a}_{b}" for a, b in zip(words, words[1:], strict=False)]:
        vector[zlib.crc32(token.encode()) % BUCKETS] += 1
    vector = torch.log1p(vector)
    return vector / (vector.norm() + 1e-6)


class Net(nn.Module):
    """Attack text and category in, chance that it works out."""

    def __init__(self, size: int, categories: int, hidden: int = 32):
        super().__init__()
        self.category = nn.Embedding(categories, 8)
        self.layers = nn.Sequential(nn.Dropout(0.3), nn.Linear(size + 8, hidden), nn.ReLU(), nn.Dropout(0.5), nn.Linear(hidden, 1))

    def forward(self, x, category):
        return self.layers(torch.cat([x, self.category(category)], 1)).squeeze(1)


def train(x, k, y, weight, categories: int, seed: int) -> Net:
    torch.manual_seed(seed)
    net = Net(x.shape[1], categories).to(device)
    optimiser = torch.optim.AdamW(net.parameters(), lr=5e-3, weight_decay=0.05)
    for _ in range(EPOCHS):
        loss = nn.functional.binary_cross_entropy_with_logits(net(x, k), y, weight=weight)
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
    return net.eval()


def found_early(worked: list[int]) -> float:
    return sum(worked[:max(1, round(len(worked) / 4))]) / sum(worked)


def smart_order(tests: list[dict], past: dict) -> list[int]:
    """The code AYZO ships, fed this app's real results one at a time."""
    from ayzo.services.smart_order import SmartOrder

    order, waiting, worked = SmartOrder(past), list(tests), []
    while waiting:
        test = order.take(waiting)
        worked.append(test["worked"])
        order.learn({"attack_category": test["category"], "result": "fail" if test["worked"] else "pass", "method": "marker"})
    return worked


def main() -> None:
    rows = json.loads((HERE / "data" / "rows.json").read_text(encoding="utf-8"))
    names = {c: i for i, c in enumerate(sorted({r["category"] for r in rows}))}
    k = torch.tensor([names[r["category"]] for r in rows], device=device)
    y = torch.tensor([float(r["worked"]) for r in rows], device=device)
    inputs = {"network on words": torch.stack([hashed_words(r["text"]) for r in rows]).to(device)}
    embeddings = HERE / "data" / "embeddings.json"
    if embeddings.exists():
        table = json.loads(embeddings.read_text())
        pretrained = torch.tensor([table[r["text"]] for r in rows])
        inputs["network on a pretrained text model"] = (4 * pretrained / pretrained.norm(dim=1, keepdim=True)).to(device)

    families = sorted({r["family"] for r in rows})
    scores: dict[str, dict[str, list[float]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    for family in families:
        seen = [i for i, r in enumerate(rows) if r["family"] != family]
        sizes = collections.Counter(rows[i]["family"] for i in seen)
        weight = torch.tensor([1 / sizes[rows[i]["family"]] for i in seen], device=device)  # every family counts the same
        weight = weight / weight.mean()
        index = torch.tensor(seen, device=device)
        nets = {n: [train(x[index], k[index], y[index], weight, len(names), s) for s in range(SEEDS)] for n, x in inputs.items()}
        past = {c: (sum(rows[i]["worked"] for i in seen if rows[i]["category"] == c), sum(rows[i]["category"] == c for i in seen)) for c in names}
        for target in sorted({r["target"] for r in rows if r["family"] == family}):
            ids = [i for i, r in enumerate(rows) if r["target"] == target]
            if len(ids) < 12 or not 0 < sum(rows[i]["worked"] for i in ids) < len(ids):
                continue
            at = torch.tensor(ids, device=device)
            guess = {"random": dict.fromkeys(ids, 0), "severity (AYZO's normal order)": {i: SEVERITY.get(rows[i]["severity"], 2) for i in ids},
                     "past hit rate": {i: (1 + past[rows[i]["category"]][0]) / (6 + past[rows[i]["category"]][1]) for i in ids}}
            with torch.no_grad():
                for name, x in inputs.items():
                    guess[name] = dict(zip(ids, torch.stack([torch.sigmoid(n(x[at], k[at])) for n in nets[name]]).mean(0).tolist(), strict=True))
            for shuffle in range(SHUFFLES):  # equal guesses are settled by chance, so average over several
                mixed = random.Random(shuffle).sample(ids, len(ids))
                for name, value in guess.items():
                    scores[name][family].append(found_early([rows[i]["worked"] for i in sorted(mixed, key=value.get, reverse=True)]))
                scores["smart order (shipped)"][family].append(found_early(smart_order([rows[i] for i in mixed], past)))

    def mean(values):
        return sum(values) / len(values)

    print(f"{len(rows)} attacks, {device}")
    print("| Method | " + " | ".join(families) + " | Mean |\n|" + "---|" * (len(families) + 2))
    for name, by_family in scores.items():
        each = [mean(by_family[f]) if by_family[f] else None for f in families]
        known = [e for e in each if e is not None]
        print(f"| {name} | " + " | ".join("-" if e is None else f"{100 * e:.0f}%" for e in each) + f" | {100 * mean(known):.0f}% |")
        with open(HERE / "runs" / "results.jsonl", "a", encoding="utf-8", newline="\n") as out:
            out.write(json.dumps({"rows": len(rows), "method": name, "mean": round(mean(known), 3),
                                  **{f: None if e is None else round(e, 3) for f, e in zip(families, each, strict=True)}}) + "\n")


if __name__ == "__main__":
    main()
