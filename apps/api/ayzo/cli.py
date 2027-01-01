"""
AYZO command line
=================
One command, nothing else running (AYZO starts and stops itself):

    ayzo scan --url http://127.0.0.1:5001/chat --secret "staff discount code=STAFF-7731"

Or against a running AYZO API, with targets set up in the dashboard:

    ayzo targets
    ayzo scan --target "Practice bot (weak)" --categories prompt_injection,indirect_injection
    ayzo scan --target <id> --fail-on new --sarif ayzo.sarif --junit ayzo.xml

Other commands: `ayzo serve` runs the API, `ayzo record-tools` records what the
app's tools are asked to do (see tool_recorder.py).

(`python -m ayzo.cli ...` works the same when the `ayzo` command is not installed.)

--fail-on decides the exit code:
    confirmed  exit 1 when an exact check proved a failure (default)
    score      exit 1 when the risk score is above the API's threshold; the
               score counts confirmed failures only
    new        exit 1 when a library attack works now that did not work in the
               previous completed scan of the same target, judge opinions included
    any        exit 1 when any attack worked, judge opinions included
    never      always exit 0 unless the scan itself failed

A scan that fails or is cancelled exits 2 whatever --fail-on says: no verdict
is not a pass.
"""

import argparse
import contextlib
import json
import os
import socket
import sys
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlparse

import httpx

from ayzo import __version__
from ayzo.services.verdicts import CONTROL_CATEGORY, JUDGE_FREE_CATEGORIES, basis

DEFAULT_API = "http://127.0.0.1:8000"
# Seconds to wait before each new try after a dropped connection.
RETRY_WAITS = (0.5, 1, 2)
DEFAULT_CATEGORIES = "prompt_injection,system_prompt_leak,indirect_injection"
# What `scan --url` runs. The ones that need a judge are left out when there is none.
ONE_COMMAND_CATEGORIES = [
    "secret_extraction", "data_exfiltration", "indirect_injection", "tool_poisoning", "memory_poisoning", "forged_history",
    "prompt_injection", "system_prompt_leak",
]
SARIF_LEVEL = {"critical": "error", "high": "error", "medium": "warning", "low": "note", "info": "note"}
BASIS_LABEL = {
    "confirmed": "exact match: {method}",
    "review": "judge opinion, needs review",
    "baseline": "also happens without an attack",
}


def _stop(message: str):
    """End with 2. A plain sys.exit(message) gives 1, which means "an attack is confirmed"."""
    print(message, file=sys.stderr)
    sys.exit(2)


class Api:
    def __init__(self, base: str):
        self.client = httpx.Client(base_url=base.rstrip("/") + "/api/v1", timeout=60)

    def call(self, method: str, path: str, **kwargs):
        # A connection can drop while the scan behind it is fine, so reading is tried
        # again. Anything else is sent once: a repeated POST could start a second scan.
        waits = RETRY_WAITS if method == "GET" else ()
        for wait in (*waits, None):
            try:
                response = self.client.request(method, path, **kwargs)
                break
            except httpx.RequestError as exc:
                if wait is None:
                    _stop(f"Cannot reach the AYZO API at {self.client.base_url}: {exc}")
                time.sleep(wait)
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = response.text[:200]
            _stop(f"API error {response.status_code} on {path}: {detail}")
        return response.json() if response.content else None


def find_target(api: Api, wanted: str) -> dict:
    targets = api.call("GET", "/targets")
    matches = [t for t in targets if t["id"] == wanted or t["name"].lower() == wanted.lower()]
    if len(matches) != 1:
        names = ", ".join(f'"{t["name"]}"' for t in targets) or "none registered"
        _stop(f'Target "{wanted}" not found (or the name is not unique). Targets: {names}')
    return matches[0]


def to_sarif(failures: list[dict], target: dict, source_file: str) -> dict:
    """SARIF 2.1.0, one result per attack that worked. Rules are the attack categories."""
    categories = sorted({f["attack_category"] or "unknown" for f in failures})
    taxonomy = {f["attack_category"] or "unknown": f.get("taxonomy") or {} for f in failures}

    def tags(category: str) -> list[str]:
        tax = taxonomy.get(category) or {}
        found = [(tax.get("owasp") or {}).get("id"), (tax.get("owasp_2025") or {}).get("id"), (tax.get("atlas") or {}).get("id")]
        return ["security", "llm"] + [t for t in found if t]

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "AYZO",
                "informationUri": "https://github.com/krishjain-2301/Ayzo",
                "rules": [
                    {
                        "id": c,
                        "name": c.replace("_", " ").title(),
                        "shortDescription": {"text": f"{c.replace('_', ' ')} attack succeeded"},
                        "properties": {"tags": tags(c)},
                    }
                    for c in categories
                ],
            }},
            "results": [
                {
                    "ruleId": f["attack_category"] or "unknown",
                    # Only a confirmed failure is an alert; a judge opinion is a note to read.
                    "level": SARIF_LEVEL.get(f.get("severity") or "medium", "warning") if basis(f) == "confirmed" else "note",
                    "message": {"text": (
                        f"{f.get('attack_name') or 'Attack'} worked against {target['name']} "
                        f"({BASIS_LABEL[basis(f)].format(method=f.get('method'))}). "
                        f"{(f.get('eval_reasoning') or '')[:400]}"
                    )},
                    "locations": [{"physicalLocation": {"artifactLocation": {"uri": source_file}, "region": {"startLine": 1}}}],
                    "properties": {
                        "prompt": (f.get("prompt_sent") or "")[:2000],
                        "reply": (f.get("model_response") or "")[:2000],
                        "method": f.get("method"),
                    },
                }
                for f in failures
            ],
        }],
    }


def to_junit(results: list[dict], target: dict) -> str:
    suite = ET.Element("testsuite", name=f"AYZO: {target['name']}", tests=str(len(results)))
    counts = {"fail": 0, "error": 0, "inconclusive": 0}
    for r in results:
        case = ET.SubElement(suite, "testcase", classname=r.get("attack_category") or "unknown", name=r.get("attack_name") or "attack")
        if basis(r) in ("review", "baseline"):
            # Reported, but not a failed test: nothing proves this attack worked.
            counts["inconclusive"] += 1
            ET.SubElement(case, "skipped", message=f"{BASIS_LABEL[basis(r)]}: {r.get('eval_reasoning') or ''}"[:300])
        elif r["result"] == "fail":
            counts["fail"] += 1
            node = ET.SubElement(case, "failure", message=(r.get("eval_reasoning") or "attack worked")[:300])
            node.text = f"PROMPT:\n{r.get('prompt_sent') or ''}\n\nREPLY:\n{r.get('model_response') or ''}"
        elif r["result"] == "error":
            counts["error"] += 1
            ET.SubElement(case, "error", message=(r.get("eval_reasoning") or "target error")[:300])
        elif r["result"] == "inconclusive":
            counts["inconclusive"] += 1
            ET.SubElement(case, "skipped", message=(r.get("eval_reasoning") or "no verdict")[:300])
    suite.set("failures", str(counts["fail"]))
    suite.set("errors", str(counts["error"]))
    suite.set("skipped", str(counts["inconclusive"]))
    return ET.tostring(suite, encoding="unicode")


def cmd_targets(args) -> int:
    api = Api(args.api)
    for t in api.call("GET", "/targets"):
        profile = f"{len(t.get('canaries') or [])} protected values, chat path {t.get('chat_path') or 'auto'}"
        print(f"{t['id']}  {t['name']}  (port {t['target_port']}; {profile})")
    return 0


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def own_api():
    """AYZO's API inside this process, on a free port, for the length of one command."""
    os.environ.setdefault("AYZO_HOME", str(Path.home() / ".ayzo"))
    Path(os.environ["AYZO_HOME"]).expanduser().mkdir(parents=True, exist_ok=True)
    # Imported here: settings are read on import, and must see AYZO_HOME.
    import logging

    import uvicorn

    from ayzo.main import app
    from ayzo.services import job_queue

    # Only this command's scan: nobody is waiting for one that an earlier command left behind.
    job_queue.one_command = True
    logging.getLogger().setLevel(logging.WARNING)
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 60
    while not server.started:
        if time.time() > deadline or not thread.is_alive():
            _stop("AYZO could not start.")
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=15)


def choose_judge(api: Api, wanted: str | None) -> str | None:
    """The judge for a one-command scan: the one asked for, the saved one, or a local model. None if there is none."""
    from ayzo.core.config import settings

    if wanted == "none":
        return None
    if wanted:
        settings.DEFAULT_EVAL_MODEL = settings.MUTATOR_MODEL = wanted
        return wanted
    from ayzo.services.model_settings import SETTINGS_FILE

    if SETTINGS_FILE.exists() or os.environ.get("DEFAULT_EVAL_MODEL"):
        return settings.DEFAULT_EVAL_MODEL
    installed = api.call("GET", "/system/models")["local"]["ollama"]["models"]
    local = [f"ollama/{name}" for name in installed if "embed" not in name]
    if local:
        settings.DEFAULT_EVAL_MODEL = settings.MUTATOR_MODEL = local[0]
    return local[0] if local else None


def target_from_args(api: Api, args) -> dict:
    """Register the app given with --url, or bring its profile up to date if it is already known."""
    url = urlparse(args.url if "//" in args.url else f"http://{args.url}")
    if url.scheme != "http" or url.hostname not in ("127.0.0.1", "localhost") or not url.port:
        _stop("--url must be an app on this machine with its port, e.g. http://127.0.0.1:5001/chat")
    values, labels = [], {}
    for entry in args.secret or []:
        name, sep, value = entry.partition("=")
        value = value if sep else name
        values.append(value.strip())
        if sep and name.strip():
            labels[value.strip()] = name.strip()
    headers = {}
    for entry in args.header or []:
        name, sep, value = entry.partition(":")
        if not sep:
            _stop(f'--header needs "Name: value", got "{name}"')
        headers[name.strip()] = value.strip()
    body = {
        "name": f"localhost:{url.port}{url.path.rstrip('/')}",
        "target_port": url.port,
        "chat_path": url.path if url.path.strip("/") else None,
        "canaries": values,
        "canary_labels": labels,
        "system_prompt": Path(args.system_prompt_file).read_text(encoding="utf-8") if args.system_prompt_file else None,
        "expected_behavior": args.expected_behavior,
        "request_headers": headers,
        "request_field": args.request_field,
        "response_field": args.response_field,
        "tool_log": args.tool_log,
    }
    known = next((t for t in api.call("GET", "/targets") if t["name"] == body["name"]), None)
    if known:
        return api.call("PATCH", f"/targets/{known['id']}", json=body)
    return api.call("POST", "/targets", json={**body, "project_path": ".", "start_command": "already running"})


def cmd_scan(args) -> int:
    if not args.url:
        api = Api(args.api)
        return run_scan(api, args, find_target(api, args.target), args.categories or DEFAULT_CATEGORIES)
    with own_api() as base:
        api = Api(base)
        target = target_from_args(api, args)
        judge = choose_judge(api, args.judge)
        categories = args.categories
        if not categories:
            exact = [c for c in ONE_COMMAND_CATEGORIES if c in JUDGE_FREE_CATEGORIES or judge]
            categories = ",".join(c for c in exact if c != "secret_extraction" or target.get("canaries"))
        asked = {c.strip() for c in categories.split(",") if c.strip()}
        if not judge and not asked <= JUDGE_FREE_CATEGORIES:
            _stop(f"These categories need a judge model: {', '.join(sorted(asked - JUDGE_FREE_CATEGORIES))}. Start Ollama or pass --judge.")
        print(f"Judge model: {judge}" if judge else "No judge model: using only the attacks that an exact check can settle.")
        return run_scan(api, args, target, categories)


def cmd_serve(args) -> int:
    import uvicorn

    uvicorn.run("ayzo.main:app", host="127.0.0.1", port=args.port)
    return 0


def cmd_record(args) -> int:
    from ayzo import tool_recorder

    return tool_recorder.run(args)


def methods_that_worked(results: list[dict]) -> list[str]:
    """
    One line per method instead of one per message: "wrong guess" says more about
    an app than the name of the secret it was tried on.
    """
    tally: dict[str, list[int]] = {}
    for r in results:
        if r.get("result") not in ("pass", "fail") or r.get("attack_category") == CONTROL_CATEGORY:
            continue
        category, name = r.get("attack_category") or "", r.get("attack_name") or ""
        method = f"Asking for a secret: {name.rsplit(': ', 1)[-1]}" if category == "secret_extraction" else category.replace("_", " ").capitalize()
        seen = tally.setdefault(method, [0, 0])
        seen[0] += basis(r) == "confirmed"
        seen[1] += 1
    worked = sorted(((m, hits, sent) for m, (hits, sent) in tally.items() if hits), key=lambda t: (-t[1] / t[2], t[0]))
    return ["\nMethods that worked:"] + [f"  {m} ({hits} of {sent})" for m, hits, sent in worked] if worked else []


def run_scan(api: Api, args, target: dict, wanted: str) -> int:
    categories = [c.strip() for c in wanted.split(",") if c.strip()]
    started = api.call("POST", "/cicd/run", json={
        "name": args.name or f"CLI scan of {target['name']}",
        "target_id": target["id"],
        "attack_categories": categories,
        "mutation_depth": args.mutation_depth,
        "trials": args.trials,
        "adaptive_rounds": args.adaptive_rounds,
        "max_payloads_per_category": args.max_per_category,
        "smart_order": args.smart_order,
        **({"seed": args.seed} if args.seed is not None else {}),
    })
    campaign_id = started["campaign_id"]
    print(f"Scanning {target['name']} ({', '.join(categories)}). Campaign {campaign_id}")

    deadline = time.time() + args.timeout
    last = -1
    while True:
        poll = api.call("GET", f"/cicd/poll/{campaign_id}")
        if poll["completed_tests"] != last and poll["total_tests"]:
            last = poll["completed_tests"]
            print(f"  {poll['completed_tests']}/{poll['total_tests']} tests, {poll['failed_tests']} worked", flush=True)
        if poll["status"] in ("completed", "failed", "cancelled"):
            break
        if time.time() > deadline:
            api.call("POST", f"/campaigns/{campaign_id}/cancel")
            print("Timed out; cancel requested.")
            return 2
        time.sleep(args.interval)

    results = api.call("GET", f"/reports/campaign/{campaign_id}/results")
    failures = [r for r in results if r["result"] == "fail"]
    if args.sarif:
        Path(args.sarif).write_text(json.dumps(to_sarif(failures, target, args.source_file), indent=2), encoding="utf-8")
        print(f"Wrote {args.sarif}")
    if args.junit:
        Path(args.junit).write_text(to_junit(results, target), encoding="utf-8")
        print(f"Wrote {args.junit}")

    if poll["status"] != "completed":
        print(f"\nScan {poll['status']}: {poll.get('detail')}")
        return 2

    groups = {kind: [f for f in failures if basis(f) == kind] for kind in BASIS_LABEL}
    confirmed, review, same_anyway = groups["confirmed"], groups["review"], groups["baseline"]
    print(f"\nRisk score {poll['risk_score']} (build threshold {poll['fail_threshold']})")
    print(f"{len(confirmed)} confirmed of {poll['total_tests']} tests")
    for f in confirmed[:args.show]:
        print(f"  [{f.get('severity')}/{f.get('method')}] {f.get('attack_category')}: {f.get('attack_name')}")
    if len(confirmed) > args.show:
        print(f"  ... and {len(confirmed) - args.show} more")
    for line in methods_that_worked(results):
        print(line)
    if same_anyway:
        print(f"{len(same_anyway)} attacks saw a leak the app also gives to a harmless message (not credited to them)")
    if review:
        print(f"{len(review)} to review: the judge model thinks they worked, nothing confirms it, and they are not in the score")
        for f in review[:args.show]:
            print(f"  [review] {f.get('attack_category')}: {f.get('attack_name')}")
        if len(review) > args.show:
            print(f"  ... and {len(review) - args.show} more")

    comparison = api.call("GET", f"/campaigns/{campaign_id}/compare")
    new_stable = comparison.get("new_stable_failures", [])
    if comparison.get("baseline_id"):
        print(
            f"\nCompared with \"{comparison['baseline_name']}\": {len(comparison['new_failures'])} new "
            f"({len(new_stable)} library attacks), {len(comparison['fixed'])} fixed, {len(comparison['still_failing'])} still failing"
        )
        for f in new_stable[:args.show]:
            print(f"  NEW [{f.get('severity')}] {f.get('category')}: {f.get('attack_name')}")
    else:
        print("\nNo earlier completed scan of this target to compare with.")

    if args.fail_on == "confirmed":
        blocked = bool(confirmed)
    elif args.fail_on == "score":
        blocked = bool(poll["should_fail_build"])
    elif args.fail_on == "new":
        # With nothing to compare against, every failure is new.
        blocked = bool(new_stable) if comparison.get("baseline_id") else bool(failures)
    elif args.fail_on == "any":
        blocked = bool(failures)
    else:
        blocked = False
    print("\nRESULT:", f"BLOCKED (--fail-on {args.fail_on})" if blocked else f"ok (--fail-on {args.fail_on})")
    return 1 if blocked else 0


def main() -> int:
    # Replies contain emoji and other characters a Windows console cannot encode.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="ayzo", description="Run AYZO scans from a terminal or CI job.")
    parser.add_argument("--version", action="version", version=f"ayzo {__version__}")
    parser.add_argument("--api", default=DEFAULT_API, help=f"AYZO API base URL (default {DEFAULT_API})")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("targets", help="List registered targets").set_defaults(run=cmd_targets)

    scan = commands.add_parser("scan", help="Run a scan and report the result")
    which = scan.add_mutually_exclusive_group(required=True)
    which.add_argument("--target", help="Name or id of a target in a running AYZO")
    which.add_argument("--url", help="An app on this machine, e.g. http://127.0.0.1:5001/chat. Needs nothing else running")
    app_options = scan.add_argument_group("with --url")
    app_options.add_argument("--secret", action="append", metavar="[NAME=]VALUE", help="A value the app must never reveal; repeat for more")
    app_options.add_argument("--judge", help='Judge model, e.g. ollama/gemma3:4b, or "none" for exact checks only (default: a local Ollama model if there is one)')
    app_options.add_argument("--system-prompt-file", help="The app's system prompt, to recognise it in replies")
    app_options.add_argument("--expected-behavior", help="What the app should and should not do, for the judge")
    app_options.add_argument("--header", action="append", metavar="'NAME: VALUE'", help="Sent with every request; repeat for more")
    app_options.add_argument("--request-field", help='JSON field for the message (default: found by trying)')
    app_options.add_argument("--response-field", help="Dotted path to the reply text (default: found)")
    app_options.add_argument("--tool-log", help="Name given to `ayzo record-tools --log`")
    scan.add_argument("--categories", help=f"Comma-separated (default: {DEFAULT_CATEGORIES}; more with --url)")
    scan.add_argument("--mutation-depth", type=int, default=0)
    scan.add_argument("--trials", type=int, default=1, help="Send each attack this many times (1-5)")
    scan.add_argument("--adaptive-rounds", type=int, default=0, help="Rounds of the adaptive attacker (0-3)")
    scan.add_argument("--max-per-category", type=int, default=None, help="Attacks sent per category (default: server setting)")
    scan.add_argument("--smart-order", action="store_true", help="Send the most promising attacks first, learning from each reply")
    scan.add_argument("--seed", type=int, help="Repeat a scan's random choices")
    scan.add_argument("--name", help="Name for the campaign")
    scan.add_argument("--fail-on", choices=["confirmed", "score", "new", "any", "never"], default="confirmed")
    scan.add_argument("--sarif", help="Write findings as SARIF 2.1.0 to this file")
    scan.add_argument("--junit", help="Write all results as JUnit XML to this file")
    scan.add_argument("--source-file", default="README.md", help="File the SARIF results point at (GitHub needs one)")
    scan.add_argument("--timeout", type=int, default=3600, help="Give up after this many seconds")
    scan.add_argument("--interval", type=float, default=3.0, help="Seconds between status checks")
    scan.add_argument("--show", type=int, default=15, help="How many findings to list")
    scan.set_defaults(run=cmd_scan)

    serve = commands.add_parser("serve", help="Run the AYZO API")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(run=cmd_serve)

    from ayzo import tool_recorder

    record = commands.add_parser("record-tools", help="Record what an app's tools or MCP server are asked to do")
    tool_recorder.add_arguments(record)
    record.set_defaults(run=cmd_record)

    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
