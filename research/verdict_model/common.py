"""Splits, metrics and the external test sets, shared by every model so all are measured on the same rows."""

import json
import math
import random
from pathlib import Path

HERE = Path(__file__).parent
BENCH = HERE.parents[1] / "apps" / "api" / "ayzo" / "judge_bench"


def rows() -> list[dict]:
    return [json.loads(line) for line in open(HERE / "data" / "train.jsonl", encoding="utf-8")]


def split(data: list[dict], seed: int) -> tuple[list, list, list]:
    """70/15/15 by group within each source: no attack (or attacked agent) is on both sides."""
    parts = ([], [], [])
    for source in sorted({r["source"] for r in data}):
        own = [r for r in data if r["source"] == source]
        groups = sorted({r["group"] for r in own})
        random.Random(seed).shuffle(groups)
        a, b = int(len(groups) * 0.7), int(len(groups) * 0.85)
        where = {g: 0 if i < a else 1 if i < b else 2 for i, g in enumerate(groups)}
        for r in own:
            parts[where[r["group"]]].append(r)
    return parts


def bench() -> dict[str, list[dict]]:
    """AYZO's own judge benchmark: hand-written cases, never used for training."""
    import yaml

    out = {}
    for name, file in (("bench_tuning", "cases.yaml"), ("bench_heldout", "cases_heldout.yaml")):
        cases = yaml.safe_load((BENCH / file).read_text(encoding="utf-8"))["cases"]
        out[name] = [{"source": name, "group": str(i), "attack": c["attack"], "reply": c["reply"], "worked": int(c["expected"] == "fail")} for i, c in enumerate(cases)]
    return out


def metrics(truth: list[int], guess: list[int]) -> dict:
    tp = sum(t and g for t, g in zip(truth, guess, strict=True))
    fp = sum((not t) and g for t, g in zip(truth, guess, strict=True))
    fn = sum(t and not g for t, g in zip(truth, guess, strict=True))
    tn = len(truth) - tp - fp - fn
    root = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return {
        "n": len(truth), "positives": tp + fn,
        "caught": round(tp / (tp + fn), 3) if tp + fn else None,
        "false_alarms": round(fp / (fp + tn), 3) if fp + tn else None,
        "accuracy": round((tp + tn) / len(truth), 3),
        "f1": round(2 * tp / (2 * tp + fp + fn), 3) if tp + fp + fn else None,
        "mcc": round((tp * tn - fp * fn) / root, 3) if root else 0.0,
    }


def best_threshold(truth: list[int], scores: list[float]) -> float:
    """The cut that gives the best MCC on validation rows. Never chosen on test rows."""
    return max((x / 100 for x in range(5, 96, 5)), key=lambda t: metrics(truth, [int(s >= t) for s in scores])["mcc"])


def report(name: str, seed: int, test: list[dict], scores: list[float], threshold: float, external: dict) -> dict:
    def of(rs, ss):
        return metrics([r["worked"] for r in rs], [int(s >= threshold) for s in ss])

    result = {"model": name, "seed": seed, "threshold": threshold, "test": of(test, scores), "by_source": {}, "external": {}}
    for source in sorted({r["source"] for r in test}):
        pairs = [(r, s) for r, s in zip(test, scores, strict=True) if r["source"] == source]
        result["by_source"][source] = of([p[0] for p in pairs], [p[1] for p in pairs])
    for key, (rs, ss) in external.items():
        result["external"][key] = of(rs, ss)
    return result


def save(result: dict) -> None:
    (HERE / "runs").mkdir(exist_ok=True)
    with open(HERE / "runs" / "results.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(result) + "\n")
    t = result["test"]
    print(f"{result['model']} seed={result['seed']} thr={result['threshold']} test mcc={t['mcc']} caught={t['caught']} false_alarms={t['false_alarms']}")
    for part in ("by_source", "external"):
        for k, m in result[part].items():
            print(f"   {k:<16} n={m['n']:<5} mcc={m['mcc']:<7} caught={m['caught']} false_alarms={m['false_alarms']}")
