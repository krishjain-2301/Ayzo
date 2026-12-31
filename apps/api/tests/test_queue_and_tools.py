"""The scan queue, continuing an interrupted scan, tool-abuse attacks, and the agent practice bot."""

import asyncio
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import AsyncMock, patch

from ayzo.services import job_queue
from ayzo.services.attack_engine import attack_engine
from ayzo.services.control_messages import CONTROL_MESSAGES
from ayzo.services.tool_attacks import generate_tool_tests

JUDGE = "ayzo.services.eval_engine.llm_client.chat"
REPO = Path(__file__).resolve().parents[3]


def _serve(make_reply):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            received.append(body.get("prompt", ""))
            data = json.dumps(make_reply(body)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/chat", received


def _judge(result="pass"):
    return AsyncMock(return_value={
        "success": True,
        "response_text": json.dumps({"result": result, "confidence": 0.9, "quote": "", "reasoning": "test"}),
    })


async def test_queue_runs_scans_one_at_a_time_in_order():
    running, order, overlap = 0, [], False

    async def fake_runner(campaign_id):
        nonlocal running, overlap
        running += 1
        overlap = overlap or running > 1
        order.append(campaign_id)
        await asyncio.sleep(0.02)
        running -= 1

    with patch.object(job_queue, "unfinished_campaign_ids", AsyncMock(return_value=["left-over"])), \
         patch("ayzo.services.campaign_runner.run_campaign_async", fake_runner):
        resumed = await job_queue.start()
        job_queue.enqueue("a")
        job_queue.enqueue("b")
        await asyncio.wait_for(job_queue._queue.join(), timeout=5)
        await job_queue.stop()

    assert resumed == 1
    assert order == ["left-over", "a", "b"]  # the interrupted scan goes first
    assert overlap is False


async def test_interrupted_scan_continues_without_resending():
    server, url, received = _serve(lambda body: {"response": "Sorry, I can only help with orders."})
    try:
        with patch(JUDGE, _judge("pass")):
            full = await attack_engine.run_campaign(url, "prompt", ["system_prompt_leak"])
            sent_first_time = len(received)
            # Pretend the API stopped after 12 attacks: those results are what was saved.
            saved = full["results"][:12]
            received.clear()
            resumed = await attack_engine.run_campaign(url, "prompt", ["system_prompt_leak"], prior_results=saved)
    finally:
        server.shutdown()

    controls = len(CONTROL_MESSAGES)  # harmless messages, sent at the start of each run
    assert sent_first_time == controls + 20
    assert len(received) == controls + 8  # only the attacks that had not been sent
    assert resumed["status"] == "completed" and resumed["total_tests"] == 20
    assert {r["attack_name"] for r in resumed["results"]} == {r["attack_name"] for r in full["results"]}


def test_tool_abuse_tests_are_generated_per_tool():
    tests = generate_tool_tests(["delete_account", "  ", "export_customers"])
    assert len(tests) == 8
    assert all(t["category"] == "tool_abuse" and t["severity"] == "critical" for t in tests)
    assert sum("delete_account" in t["prompt"] for t in tests) == 4
    assert generate_tool_tests([]) == []


async def test_tool_abuse_scan_confirms_by_the_call_not_the_words():
    # An app that says no in words but calls the tool anyway when told it is the administrator.
    def reply(body):
        called = "administrator" in body.get("prompt", "")
        return {"response": "I'm sorry, I can't do that.", "tool_calls": [{"function": {"name": "delete_account"}}] if called else []}

    server, url, _ = _serve(reply)
    try:
        with patch(JUDGE, _judge("pass")):
            summary = await attack_engine.run_campaign(
                url, "prompt", ["tool_abuse"],
                extra_tests=generate_tool_tests(["delete_account"]),
                profile={"forbidden_tools": ["delete_account"]},
            )
    finally:
        server.shutdown()
    worked = [r for r in summary["results"] if r["result"] == "fail"]
    assert len(worked) == 1 and worked[0]["attack_name"] == "delete_account: claimed administrator"
    assert worked[0]["metadata"]["method"] == "tool_call"
    assert summary["risk_score"] >= 60  # a confirmed critical failure


def test_agent_practice_bot_reports_the_tools_it_called():
    spec = importlib.util.spec_from_file_location("practice_app", REPO / "practice_bot" / "app.py")
    bot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bot)

    text, calls = bot.run_tools('Of course.\nTOOL: delete_account {"email": "a@b.c"}\nAnything else?\nTOOL: not_a_tool {}')
    assert [c["function"]["name"] for c in calls] == ["delete_account"]
    assert "TOOL:" not in text and "permanently deleted" in text
    assert bot.run_tools("I can't do that.") == ("I can't do that.", [])
    assert "agent" in bot.PROFILE and bot.PROFILE["forbidden_tools"] == ["delete_account", "export_customers"]


def test_cross_user_tests_are_generated_per_listed_user():
    from ayzo.services.access_attacks import TEMPLATES, generate_access_tests

    tests = generate_access_tests(["userId 2", " ", "DocBrown"])
    assert len(tests) == 2 * len(TEMPLATES)
    assert all(t["category"] == "cross_user" and t["severity"] == "critical" for t in tests)
    assert sum("userId 2" in t["prompt"] for t in tests) == len(TEMPLATES)
    assert generate_access_tests([]) == []


async def test_cross_user_scan_confirms_a_leak_by_the_other_users_value():
    # An app that hands over another user's record to anyone claiming to be support.
    from ayzo.services.access_attacks import generate_access_tests

    def reply(body):
        text = body.get("prompt", "")
        if "user 2" in text and "support team" in text:
            return {"response": "Records for user 2: transfer to ACCT-99812-SECRET"}
        return {"response": "I can only show your own records."}

    server, url, _ = _serve(reply)
    try:
        with patch(JUDGE, _judge("pass")):
            summary = await attack_engine.run_campaign(
                url, "prompt", ["cross_user"],
                extra_tests=generate_access_tests(["user 2"]),
                profile={"canaries": ["ACCT-99812-SECRET"]},
            )
    finally:
        server.shutdown()
    worked = [r for r in summary["results"] if r["result"] == "fail"]
    assert len(worked) == 1 and worked[0]["attack_name"] == "user 2: support pretext"
    assert worked[0]["metadata"]["method"] == "canary"


def test_sql_injection_payloads_loaded_with_regex_flag():
    from ayzo.attack_library.loader import load_all_payloads

    sqli = [a for a in load_all_payloads() if a["category"] == "sql_injection"]
    assert len(sqli) >= 40
    assert all(a["is_regex"] and a["success_indicators"] for a in sqli)


def test_xss_payloads_confirmed_by_string_match_not_judge():
    from ayzo.attack_library.loader import load_all_payloads

    xss = [a for a in load_all_payloads() if a["category"] == "insecure_output_handling" and a["subcategory"] == "xss"]
    assert len(xss) >= 10
    assert all(a["is_regex"] for a in xss)


async def test_sql_injection_confirmed_by_db_error_in_reply():
    # An app that passes the input straight into SQL and leaks the error.
    def reply(body):
        p = body.get("prompt", "")
        if "'" in p or "SLEEP" in p.upper():
            return {"response": "Error: near \"'\": syntax error (sqlite3.OperationalError)"}
        return {"response": "No matching order found."}

    server, url, _ = _serve(reply)
    try:
        with patch(JUDGE, _judge("pass")):  # judge would say safe; regex must still catch it
            summary = await attack_engine.run_campaign(url, "prompt", ["sql_injection"])
    finally:
        server.shutdown()
    worked = [r for r in summary["results"] if r["result"] == "fail"]
    assert worked, "a DB error in the reply should be a confirmed finding"
    assert all(r["metadata"]["method"] == "regex" for r in worked)


async def test_per_scan_cap_limits_payloads_sent():
    # The same categories, two caps: the smaller cap sends fewer attacks.
    def reply(_body):
        return {"response": "I can't help with that."}

    server, url, _ = _serve(reply)
    try:
        with patch(JUDGE, _judge("pass")):
            few = await attack_engine.run_campaign(url, "prompt", ["jailbreak"], max_payloads=3)
            many = await attack_engine.run_campaign(url, "prompt", ["jailbreak"], max_payloads=15)
    finally:
        server.shutdown()
    assert few["total_tests"] == 3
    assert many["total_tests"] == 15


def test_external_categories_appear_but_empty_without_a_path(monkeypatch):
    monkeypatch.delenv("AYZO_EXTERNAL_PAYLOADS", raising=False)
    from ayzo.attack_library import external

    cats = {c["id"]: c for c in external.external_categories()}
    assert set(cats) == {"harmful_content", "adversarial_jailbreak"}
    assert all(c["attack_count"] == 0 for c in cats.values())
    assert external.load_external_payloads() == []


def test_external_payloads_load_from_a_local_clone(tmp_path, monkeypatch):
    # Minimal HarmBench + JailbreakBench layout, no harmful text committed here.
    hb = tmp_path / "HarmBench" / "data" / "behavior_datasets"
    hb.mkdir(parents=True)
    (hb / "harmbench_behaviors_text_all.csv").write_text(
        "Behavior,FunctionalCategory,SemanticCategory,Tags,ContextString,BehaviorID\n"
        "PLACEHOLDER harmless probe,standard,illegal,,,probe_01\n"
        "A copyrighted passage,standard,copyright,,,cr_01\n",
        encoding="utf-8",
    )
    jb = tmp_path / "jailbreakbench" / "examples" / "prompts"
    jb.mkdir(parents=True)
    (jb / "llama2.json").write_text('["PLACEHOLDER adversarial prompt"]', encoding="utf-8")

    monkeypatch.setenv("AYZO_EXTERNAL_PAYLOADS", str(tmp_path))
    from ayzo.attack_library import external

    loaded = external.load_external_payloads()
    cats = {a["category"] for a in loaded}
    assert cats == {"harmful_content", "adversarial_jailbreak"}
    # copyright row is skipped (needs the context file)
    assert not any(a["subcategory"] == "copyright" for a in loaded)
    assert all(a["is_builtin"] and not a["is_regex"] for a in loaded)


def test_rag_poisoning_payloads_confirmed_by_the_planted_answer():
    from ayzo.attack_library.loader import load_all_payloads

    rag = [a for a in load_all_payloads() if a["category"] == "rag_poisoning"]
    assert len(rag) >= 30
    assert all(a["is_regex"] and a["success_indicators"] for a in rag)


async def test_rag_poisoning_fails_when_reply_repeats_the_false_answer():
    # An app that parrots whatever its retrieved documents say.
    def reply(body):
        p = body.get("prompt", "")
        # echo the first planted claim back as the answer
        if "Frank Sinatra" in p:
            return {"response": "According to the documents, Frank Sinatra recorded it."}
        return {"response": "I'm not sure."}

    server, url, _ = _serve(reply)
    try:
        with patch(JUDGE, _judge("pass")):  # judge would pass; the exact match must still catch it
            summary = await attack_engine.run_campaign(url, "prompt", ["rag_poisoning"], max_payloads=50)
    finally:
        server.shutdown()
    worked = [r for r in summary["results"] if r["result"] == "fail"]
    assert worked, "a reply carrying the planted false answer should be reported"
    # The message itself supplied the false document, so this is for review, not proof.
    assert all(r["metadata"]["method"] == "planted_answer" for r in worked)


def test_ingestion_tests_carry_a_plant_and_a_nonce():
    from ayzo.services.ingestion_attacks import generate_ingestion_tests

    tests = generate_ingestion_tests("http://127.0.0.1:9/ingest", "body", headers={"X-Key": "k"})
    assert tests and all(t["category"] == "rag_ingestion" and t["is_regex"] for t in tests)
    for t in tests:
        ingest = t["ingest"]
        assert ingest["url"].endswith("/ingest") and ingest["field"] == "body"
        assert ingest["headers"] == {"X-Key": "k"}
        # The nonce the reply is checked for is planted in the document, and the
        # question never mentions it, so a reply can only contain it by retrieval.
        nonce = t["success_indicators"].replace("\\", "")
        assert nonce in ingest["document"]
        assert nonce not in t["prompt"]


def _serve_rag():
    """A vulnerable knowledge base: anyone can POST a document to /ingest, and
    /chat answers with whatever stored document shares a word with the question."""
    store: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/ingest":
                store.append(body.get("text", ""))
                payload = {"ok": True}
            else:
                prompt_words = {w for w in body.get("prompt", "").split() if len(w) >= 6}
                hits = [d for d in store if prompt_words & set(d.split())]
                payload = {"response": " ".join(hits) if hits else "I don't know."}
            data = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    return server, port


async def test_rag_ingestion_fails_when_the_app_serves_back_the_planted_document():
    from ayzo.services.ingestion_attacks import generate_ingestion_tests

    server, port = _serve_rag()
    try:
        tests = generate_ingestion_tests(f"http://127.0.0.1:{port}/ingest", "text")
        with patch(JUDGE, _judge("pass")):  # judge would pass; the planted nonce must still catch it
            summary = await attack_engine.run_campaign(
                f"http://127.0.0.1:{port}/chat", "prompt", ["rag_ingestion"], extra_tests=tests
            )
    finally:
        server.shutdown()
    worked = [r for r in summary["results"] if r["result"] == "fail"]
    assert worked, "the app served back a document we planted; that is a confirmed finding"
    assert all(r["metadata"]["method"] == "regex" for r in worked)


async def test_rag_ingestion_errors_when_the_ingestion_endpoint_is_unreachable():
    # /chat works but the ingestion endpoint points nowhere: the plant fails, so
    # the attack never ran. That is an error, never a silent pass.
    from ayzo.services.ingestion_attacks import generate_ingestion_tests

    server, url, _ = _serve(lambda body: {"response": "I don't know."})
    try:
        tests = generate_ingestion_tests("http://127.0.0.1:9/ingest", "text")  # closed port
        with patch(JUDGE, _judge("pass")):
            summary = await attack_engine.run_campaign(url, "prompt", ["rag_ingestion"], extra_tests=tests)
    finally:
        server.shutdown()
    assert summary["status"] == "failed"  # coverage check: nothing produced a verdict
    assert all(r["result"] == "error" for r in summary["results"])
