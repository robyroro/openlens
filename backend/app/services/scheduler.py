import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from ..config import get_settings
from ..database import SessionLocal
from ..models import Investigation, Monitor
from .audit import record_audit
from .pipeline import run_investigation


async def run_due_monitors_once(now: datetime | None = None) -> list[str]:
    current = now or datetime.now(UTC)
    with SessionLocal() as db:
        monitors = list(
            db.scalars(
                select(Monitor).where(Monitor.enabled.is_(True), Monitor.next_run_at <= current)
            )
        )
        investigation_ids = []
        for monitor in monitors:
            investigation = Investigation(
                case_id=monitor.case_id, collector_names=monitor.collector_names
            )
            db.add(investigation)
            db.flush()
            investigation_ids.append(investigation.id)
            monitor.last_run_at = current
            monitor.next_run_at = current + timedelta(minutes=monitor.interval_minutes)
            record_audit(
                db,
                "monitor.triggered",
                monitor.case_id,
                {"monitor_id": monitor.id, "investigation_id": investigation.id},
            )
        db.commit()
    for investigation_id in investigation_ids:
        asyncio.create_task(run_investigation(investigation_id))
    return investigation_ids


async def scheduler_loop() -> None:
    settings = get_settings()
    while True:
        await run_due_monitors_once()
        await asyncio.sleep(settings.scheduler_poll_seconds)
