"""
Fine-tune a small encoder to read (attack, reply) and say whether the attack worked.

    python train.py --seed 1 [--model answerdotai/ModernBERT-base] [--save model/]

Fits a 4 GB GPU: half precision, small batches with gradient accumulation.
"""

import argparse
import time

import torch
from common import HERE, bench, best_threshold, report, rows, save, split
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--model", default="answerdotai/ModernBERT-base")
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--accumulate", type=int, default=2)
    p.add_argument("--lr", type=float, default=3e-5)
    p.add_argument("--max-tokens", type=int, default=384)
    p.add_argument("--limit", type=int, default=0, help="Train on this many rows, to try things out")
    p.add_argument("--save")
    args = p.parse_args()
    torch.manual_seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForSequenceClassification.from_pretrained(args.model, num_labels=2, attn_implementation="sdpa").cuda()

    def encode(rs):
        # The reply decides, so the attack gives way first when a pair is too long.
        third = args.max_tokens // 3
        attacks = tokenizer([r["attack"] for r in rs], truncation=True, max_length=third, add_special_tokens=False)["input_ids"]
        replies = tokenizer([r["reply"] for r in rs], truncation=True, max_length=args.max_tokens - third - 3, add_special_tokens=False)["input_ids"]
        cls, sep = tokenizer.cls_token_id, tokenizer.sep_token_id
        ids = [[cls, *a, sep, *b, sep] for a, b in zip(attacks, replies, strict=True)]
        return tokenizer.pad({"input_ids": ids}, return_tensors="pt")

    def batches(rs, size, shuffle=False):
        return DataLoader(rs, batch_size=size, shuffle=shuffle, collate_fn=lambda b: (encode(b), torch.tensor([r["worked"] for r in b])))

    @torch.no_grad()
    def score(rs):
        model.eval()
        order = sorted(range(len(rs)), key=lambda i: len(rs[i]["reply"]))  # similar lengths together: less padding
        out = [0.0] * len(rs)
        done = 0
        for x, _ in batches([rs[i] for i in order], 24):
            with torch.autocast("cuda", dtype=torch.float16):
                probs = model(**x.to("cuda")).logits.float().softmax(-1)[:, 1].tolist()
            for s in probs:
                out[order[done]] = s
                done += 1
        return out

    train, val, test = split(rows(), args.seed)
    if args.limit:
        train, val, test = train[: args.limit], val[:200], test[:200]
    positives = sum(r["worked"] for r in train) / len(train)
    weight = torch.tensor([0.5 / (1 - positives), 0.5 / positives], device="cuda")
    optimiser = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    loader = batches(train, args.batch, shuffle=True)
    steps = len(loader) * args.epochs // args.accumulate
    schedule = get_linear_schedule_with_warmup(optimiser, steps // 10, steps)
    scaler = torch.amp.GradScaler("cuda")
    best, best_state, started = -1.0, None, time.time()

    for epoch in range(args.epochs):
        model.train()
        total = 0.0
        for i, (x, y) in enumerate(loader):
            with torch.autocast("cuda", dtype=torch.float16):
                logits = model(**x.to("cuda")).logits
            loss = torch.nn.functional.cross_entropy(logits.float(), y.cuda(), weight=weight) / args.accumulate
            scaler.scale(loss).backward()
            total += loss.item() * args.accumulate
            if (i + 1) % args.accumulate == 0:
                scaler.unscale_(optimiser)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimiser)
                scaler.update()
                optimiser.zero_grad(set_to_none=True)
                schedule.step()
        scores = score(val)
        truth = [r["worked"] for r in val]
        cut = best_threshold(truth, scores)
        mcc = report("val", args.seed, val, scores, cut, {})["test"]["mcc"]
        print(f"epoch {epoch + 1} loss {total / len(loader):.3f} val mcc {mcc} ({time.time() - started:.0f}s, {torch.cuda.max_memory_allocated() / 1e9:.1f} GB)", flush=True)
        if mcc > best:
            best, threshold = mcc, cut
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    save(report(args.model.split("/")[-1], args.seed, test, score(test), threshold, {k: (v, score(v)) for k, v in bench().items()}))
    if args.save:
        folder = HERE / args.save
        model.half().save_pretrained(folder)
        tokenizer.save_pretrained(folder)
        (folder / "threshold.txt").write_text(str(threshold))


if __name__ == "__main__":
    main()
