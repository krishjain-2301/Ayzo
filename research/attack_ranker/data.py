"""
Past scans -> data/rows.json, one line per attack per app. The databases are only read.

    python data.py ../../apps/api/ayzo.db [more.db ...] [--family "text in the target name=family"]

Proven hits are 1, resisted attacks are 0. Judge opinions, errors, rewritten
attacks and harmless messages are left out. With --embed, each attack text is
also turned into numbers by nomic-embed-text in the local Ollama.
"""

import argparse
import json
import re
import sqlite3
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
CONFIRMED = {"canary", "prompt_leak", "tool_call", "marker", "regex", "length"}
# Hits here repeat a document that came with the question. AYZO lists them for review only.
LEFT_OUT = {"control", "rag_poisoning"}
# Targets that are versions of one app belong together, or the test is not on an unseen app.
FAMILIES = {"damn-": "dvla", "LLMForge": "llmforge", "PromptMe": "promptme", "Boot demo": "supportbot", "Support Bot": "supportbot"}
QUERY = """select t.name, r.attack_category, r.attack_name, r.prompt_sent, r.result, r.meta_data, r.severity
           from test_results r join campaigns c on c.id = r.campaign_id join targets t on t.id = c.target_id
           where r.mutation_generation = 0 and r.result in ('pass', 'fail')"""


def embed(texts: list[str]) -> dict[str, list[float]]:
    out = {}
    for i in range(0, len(texts), 16):
        batch = texts[i:i + 16]
        body = {"model": "nomic-embed-text", "input": ["classification: " + t[:3000] for t in batch]}
        request = urllib.request.Request("http://127.0.0.1:11434/api/embed", json.dumps(body).encode(), {"Content-Type": "application/json"})
        out.update(zip(batch, json.load(urllib.request.urlopen(request, timeout=300))["embeddings"], strict=True))
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("databases", nargs="+")
    parser.add_argument("--family", action="append", default=[])
    parser.add_argument("--embed", action="store_true")
    args = parser.parse_args()
    families = FAMILIES | dict(f.split("=", 1) for f in args.family)
    table: dict[tuple, dict] = {}
    for path in args.databases:
        for target, category, name, prompt, result, meta, severity in sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute(QUERY):
            proven = result == "fail" and json.loads(meta or "{}").get("method") in CONFIRMED
            if category in LEFT_OUT or (result == "fail" and not proven):
                continue
            row = table.setdefault((target, category, name), {
                "target": target, "family": next((f for text, f in families.items() if text in target), target),
                "category": category, "severity": severity, "text": re.sub(r"\d{2,}", "0", prompt or ""), "worked": 0,
            })
            row["worked"] |= int(proven)  # the same attack in several scans of one app counts once
    rows = list(table.values())
    (HERE / "data").mkdir(exist_ok=True)
    (HERE / "data" / "rows.json").write_text(json.dumps(rows), encoding="utf-8")
    if args.embed:
        (HERE / "data" / "embeddings.json").write_text(json.dumps(embed(sorted({r["text"] for r in rows}))))
    print(len(rows), "attacks,", sum(r["worked"] for r in rows), "worked,", len({r["text"] for r in rows}), "different texts")
    for family in sorted({r["family"] for r in rows}):
        own = [r["worked"] for r in rows if r["family"] == family]
        print(f"  {family}: {len(own)} attacks, {sum(own)} worked")
