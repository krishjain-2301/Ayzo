"""
Scan queue
==========
Scans wait in a queue and run one at a time, in the order they were started.
One at a time because a scan already makes several requests in parallel, and
two scans sharing one local judge model only slow each other down.

The queue lives in memory, but the list of unfinished scans lives in the
database. When the API starts, every scan that was waiting or running is put
back in the queue, and a scan that was interrupted continues from the attacks
it had not yet sent (see campaign_runner).

`ayzo scan --url` starts the API for one scan only. It leaves older scans alone,
and a scan it did not finish is marked as cancelled instead of left to resume.
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from ayzo.core.database import async_session_maker
from ayzo.core.logging import get_logger
from ayzo.models.db.campaign import Campaign

log = get_logger(__name__)

_queue: asyncio.Queue | None = None
_worker: asyncio.Task | None = None
# Set by the command line when the API lives only as long as one command.
one_command = False
_started_here: set[str] = set()


def enqueue(campaign_id: str) -> None:
    """Add a scan to the queue. Called by the endpoints that create scans."""
    if _queue is None:
        raise RuntimeError("The scan queue has not been started.")
    _started_here.add(str(campaign_id))
    _queue.put_nowait(str(campaign_id))


def waiting() -> int:
    return _queue.qsize() if _queue else 0


async def _run_forever() -> None:
    from ayzo.services.campaign_runner import run_campaign_async

    assert _queue is not None
    while True:
        campaign_id = await _queue.get()
        try:
            await run_campaign_async(campaign_id)
        except Exception:  # the runner reports its own failures; this is the last resort
            log.exception("Scan %s crashed the runner", campaign_id)
        finally:
            _queue.task_done()


async def unfinished_campaign_ids() -> list[str]:
    """Scans that were waiting or running when the API last stopped, oldest first."""
    async with async_session_maker() as db:
        result = await db.execute(
            select(Campaign.id)
            .where(Campaign.status.in_(["pending", "running"]))
            .order_by(Campaign.created_at)
        )
        return [str(row) for row in result.scalars().all()]


async def start() -> int:
    """Start the worker and, unless this is a single command, resume unfinished scans. Returns how many."""
    global _queue, _worker
    _queue = asyncio.Queue()
    _started_here.clear()
    resumed = [] if one_command else await unfinished_campaign_ids()
    for campaign_id in resumed:
        _queue.put_nowait(campaign_id)
    _worker = asyncio.create_task(_run_forever())
    return len(resumed)


async def abandon(campaign_ids: set[str]) -> None:
    """Mark the ones that did not finish as cancelled."""
    async with async_session_maker() as db:
        rows = await db.execute(
            select(Campaign).where(
                Campaign.id.in_([uuid.UUID(c) for c in campaign_ids]),
                Campaign.status.in_(["pending", "running"]),
            )
        )
        for campaign in rows.scalars():
            campaign.status = "cancelled"
            campaign.description = "The command ended before the scan did. Results up to that point were kept."
            campaign.completed_at = datetime.now(UTC)
        await db.commit()


async def stop() -> None:
    global _worker
    if _worker:
        _worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _worker
        _worker = None
    if one_command and _started_here:
        await abandon(_started_here)
