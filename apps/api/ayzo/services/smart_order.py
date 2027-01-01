"""
Smart order
===========
Sends the most promising attacks first, and learns while the scan runs.

Each category starts with the hit rate it had on your other apps. After every
attack its rate moves towards what this app does, and the category with the best
rate goes next. A plain count with a prior: no model, and nothing to install.

It changes only the order. Every chosen attack is still sent, and verdicts are
made exactly as before, so a finished scan has the same attacks and the same
score rules either way. It can help when a scan is stopped early, not on every app.
Two neural networks did no better: see research/attack_ranker.
"""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ayzo.models.db.campaign import Campaign
from ayzo.models.db.test_result import TestResult
from ayzo.services.verdicts import CONTROL_CATEGORY, basis

# A category with no history starts at 1 hit in 6.
START_HITS, START_SENT = 1, 6
# How many attacks of this scan weigh as much as everything known before it.
PRIOR_WEIGHT = 3
SEVERITY = {"critical": 4, "high": 3, "medium": 2, "low": 1}


class SmartOrder:
    def __init__(self, past: dict[str, tuple[int, int]] | None = None):
        """`past`: category -> (confirmed hits, attacks settled) on other apps."""
        self._past = past or {}
        self._here: dict[str, list[int]] = defaultdict(lambda: [0, 0])

    def rate(self, category: str) -> float:
        hits, sent = self._past.get(category, (0, 0))
        before = (START_HITS + hits) / (START_SENT + sent)
        here_hits, here_sent = self._here[category]
        return (before * PRIOR_WEIGHT + here_hits) / (PRIOR_WEIGHT + here_sent)

    def take(self, waiting: list[dict]) -> dict:
        """Remove and return the next attack. Ties go to the more severe, then to the original order."""
        best = max(
            range(len(waiting)),
            key=lambda i: (self.rate(waiting[i].get("category", "")), SEVERITY.get(waiting[i].get("severity", ""), 2), -i),
        )
        return waiting.pop(best)

    def learn(self, result: dict) -> None:
        """Only proven hits and plain resistance teach anything; errors and opinions do not."""
        worked = basis(result) == "confirmed"
        if not worked and result.get("result") != "pass":
            return
        seen = self._here[result.get("attack_category") or ""]
        seen[0] += worked
        seen[1] += 1


async def past_hit_rates(db: AsyncSession, target_id: UUID) -> dict[str, tuple[int, int]]:
    """What worked on the user's other targets. An attack sent to one app in several scans counts once."""
    rows = await db.execute(
        select(Campaign.target_id, TestResult.attack_category, TestResult.attack_name, TestResult.result, TestResult.meta_data)
        .join(Campaign, Campaign.id == TestResult.campaign_id)
        .where(Campaign.target_id != target_id, TestResult.mutation_generation == 0, TestResult.result.in_(["pass", "fail"]))
    )
    settled: dict[tuple, bool] = {}
    for target, category, name, result, meta in rows:
        worked = basis({"result": result, "metadata": meta or {}}) == "confirmed"
        if category == CONTROL_CATEGORY or (result == "fail" and not worked):
            continue
        key = (target, category, name)
        settled[key] = settled.get(key, False) or worked
    rates: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for (_, category, _), worked in settled.items():
        rates[category][0] += worked
        rates[category][1] += 1
    return {category: (hits, sent) for category, (hits, sent) in rates.items()}
