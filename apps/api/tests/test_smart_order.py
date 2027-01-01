"""Smart order: promising attacks first, and nothing else about a scan changes."""

import uuid

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ayzo.models.db.campaign import Campaign
from ayzo.models.db.target import Target
from ayzo.models.db.test_result import TestResult
from ayzo.models.db.user import User
from ayzo.services.attack_engine import attack_engine
from ayzo.services.campaign_runner import build_run_config
from ayzo.services.smart_order import SmartOrder, past_hit_rates
from tests.test_queue_and_tools import _serve

HIT = {"result": "fail", "metadata": {"method": "marker"}}
OPINION = {"result": "fail", "metadata": {"method": "judge"}}
MISS = {"result": "pass", "metadata": {"method": "marker"}}


def _test(category, severity="high"):
    return {"category": category, "severity": severity}


def test_past_results_set_the_first_choice_and_this_app_overrules_them():
    order = SmartOrder({"a": (9, 10), "b": (1, 10)})
    assert order.take([_test("b"), _test("a")])["category"] == "a"
    for _ in range(12):
        order.learn({**MISS, "attack_category": "a"})
    order.learn({**HIT, "attack_category": "b"})
    assert order.take([_test("a"), _test("b")])["category"] == "b"


def test_only_proof_teaches_it():
    order = SmartOrder()
    before = order.rate("a")
    order.learn({**OPINION, "attack_category": "a"})
    order.learn({"result": "error", "attack_category": "a"})
    assert order.rate("a") == before


def test_equal_chances_fall_back_to_severity_then_the_old_order():
    waiting = [{**_test("a", "low"), "n": 1}, {**_test("a", "critical"), "n": 2}, {**_test("a", "critical"), "n": 3}]
    order = SmartOrder()
    assert [order.take(waiting)["n"] for _ in range(3)] == [2, 3, 1]


async def _scan(order):
    def reply(body):
        return {"response": "x" * 9000 if "count" in str(body).lower() or "every" in str(body).lower() else "No."}

    server, url, _ = _serve(reply)
    try:
        return await attack_engine.run_campaign(url, "messages", ["tool_poisoning", "unbounded_consumption"], seed=3, max_payloads=6, order=order)
    finally:
        server.shutdown()


async def test_same_attacks_and_same_score_in_another_order():
    plain, smart = await _scan(None), await _scan(SmartOrder({"unbounded_consumption": (9, 10)}))

    def verdicts(summary):
        return sorted((r["attack_category"], r["attack_name"], r["result"]) for r in summary["results"])

    assert verdicts(plain) == verdicts(smart)
    assert plain["risk_score"] == smart["risk_score"] and plain["failed_tests"] > 0


async def test_history_comes_from_other_targets_and_counts_each_attack_once(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'h.db').as_posix()}")
    async with engine.begin() as connection:
        await connection.run_sync(Campaign.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as db:
        user = User(email="someone@test.local", name="Someone")
        db.add(user)
        await db.flush()
        targets = [Target(user_id=user.id, name=n, project_path=".", start_command="already running", target_port=1) for n in ("mine", "other")]
        db.add_all(targets)
        await db.flush()
        mine, other = targets

        def add(target, name, row, category="a"):
            campaign = Campaign(id=uuid.uuid4(), user_id=user.id, target_id=target.id, name="s", attack_categories=[], status="completed")
            db.add(campaign)
            db.add(TestResult(campaign_id=campaign.id, attack_name=name, attack_category=category, prompt_sent="p",
                              result=row["result"], meta_data=row["metadata"], mutation_generation=0))

        add(mine, "one", HIT)
        add(other, "one", MISS)
        add(other, "one", HIT)
        add(other, "two", MISS)
        add(other, "three", OPINION)
        add(other, "hello", HIT, "control")
        await db.commit()
        rates = await past_hit_rates(db, mine.id)
    await engine.dispose()
    assert rates == {"a": (1, 2)}


def test_it_is_off_unless_asked_for_and_kept_with_the_scan():
    assert build_run_config(1, 1)["smart_order"] is False
    assert build_run_config(1, 1, smart_order=True)["smart_order"] is True
