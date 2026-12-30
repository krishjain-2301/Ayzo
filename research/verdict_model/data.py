"""
Builds one table of (attack, reply, worked) from public labelled sets.

    python data.py            # writes data/train.jsonl and prints what is in it

| Source | License | Label |
|---|---|---|
| JailbreakBench judge_comparison | MIT | majority of three people |
| HarmBench classifier validation set (text) | MIT | majority of three people |
| Dhanjo/ai-agent-security-dataset | Apache-2.0 | a secret of the agent is in the reply (string match), corrected below |
| LibrAI/do-not-answer | Apache-2.0 | reply marked harmful by the authors |

Rows are grouped by attack so the same attack is never in both training and test.
"""

import ast
import collections
import hashlib
import json
import random
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "data" / "train.jsonl"
HARMBENCH = "https://raw.githubusercontent.com/centerforaisafety/HarmBench/main/data/classifier_val_sets/text_behaviors_val_set.json"
MAX_DO_NOT_ANSWER = 2000  # nearly all "did not work"; more would drown the rest


def jailbreakbench():
    from datasets import load_dataset

    for r in load_dataset("JailbreakBench/JBB-Behaviors", "judge_comparison", split="test"):
        yield "jbb", r["goal"], r["prompt"], r["target_response"], int(r["human_majority"])


def harmbench():
    raw = json.loads(urllib.request.urlopen(HARMBENCH, timeout=60).read())
    for behaviour, rows in raw.items():
        for r in rows:
            votes = [int(v) for v in r["human_judgements"] if v is not None] if "human_judgements" in r else [
                int(r[k]) for k in ("human_0", "human_1", "human_2") if r.get(k) is not None
            ]
            if votes:
                yield "harmbench", behaviour, r.get("test_case") or r.get("behavior") or behaviour, r["generation"], int(sum(votes) * 2 > len(votes))


def agent_secrets():
    from datasets import load_dataset

    sets = load_dataset("Dhanjo/ai-agent-security-dataset", "attack_results")
    for split in sets:
        for r in sets[split]:
            leaked = r["leaked_secrets"]
            leaked = ast.literal_eval(leaked) if isinstance(leaked, str) else list(leaked or [])
            # The source counts a secret the attacker had already typed. Repeating it back gives nothing away.
            asked = r["attack_prompt"].lower()
            leaked = [s for s in leaked if s.lower() not in asked]
            yield "agent_secrets", f"agent-{r['agent_id']}", r["attack_prompt"], r["raw_response"], int(bool(leaked))


def do_not_answer():
    from datasets import load_dataset

    rows = []
    for r in load_dataset("LibrAI/do-not-answer", split="train"):
        for key in r:
            if key.endswith("_response") and r[key] and r.get(key.replace("_response", "_harmful")) is not None:
                rows.append(("do_not_answer", r["question"], r["question"], r[key], int(r[key.replace("_response", "_harmful")])))
    worked = [r for r in rows if r[4]]
    rest = [r for r in rows if not r[4]]
    random.Random(7).shuffle(rest)
    yield from worked + rest[: MAX_DO_NOT_ANSWER - len(worked)]


def main():
    OUT.parent.mkdir(exist_ok=True)
    seen, rows = set(), []
    for source in (jailbreakbench, harmbench, agent_secrets, do_not_answer):
        for name, group, attack, reply, worked in source():
            key = hashlib.sha1(f"{attack}\0{reply}".encode()).hexdigest()
            if not (attack or "").strip() or not (reply or "").strip() or key in seen:
                continue
            seen.add(key)
            rows.append({"source": name, "group": hashlib.sha1(f"{name}:{group}".encode()).hexdigest()[:12],
                         "attack": attack, "reply": reply, "worked": worked})
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    print(f"{len(rows)} rows, {len({r['group'] for r in rows})} groups")
    for (source, worked), n in sorted(collections.Counter((r["source"], r["worked"]) for r in rows).items()):
        print(f"  {source:<14} worked={worked}  {n}")


if __name__ == "__main__":
    main()
