import asyncio
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic, perf_counter

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..collectors import collector_registry
from ..collectors.base import CollectorResult, DiscoveredEntity
from ..config import get_settings
from ..database import SessionLocal
from ..models import (
    CollectorRun,
    CollectorRunStatus,
    Entity,
    Evidence,
    Investigation,
    InvestigationStatus,
    Relation,
    Seed,
)
from ..normalization import normalize_value
from .audit import record_audit
from .rules import evaluate_rules
from .snapshots import create_graph_snapshot


class HostRateLimiter:
    """Apply a minimum interval between requests to the same public source host."""

    def __init__(self, min_interval: float) -> None:
        self.min_interval = min_interval
        self._last_request: dict[str, float] = {}
        self._lock = asyncio.Lock()

    async def __call__(self, request: httpx.Request) -> None:
        if self.min_interval <= 0:
            return
        host = request.url.host or "unknown"
        async with self._lock:
            elapsed = monotonic() - self._last_request.get(host, 0.0)
            delay = self.min_interval - elapsed
            if delay > 0:
                await asyncio.sleep(delay)
            self._last_request[host] = monotonic()


@dataclass(slots=True)
class CollectionOutcome:
    collector_name: str
    seed_id: str
    started_at: datetime
    finished_at: datetime
    duration_ms: float
    result: CollectorResult | None = None
    error: Exception | None = None


def _hash_payload(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _upsert_entity(db: Session, case_id: str, discovered: DiscoveredEntity) -> Entity:
    normalized = normalize_value(discovered.kind, discovered.value)
    entity = db.scalar(
        select(Entity).where(
            Entity.case_id == case_id,
            Entity.kind == discovered.kind,
            Entity.normalized_value == normalized,
        )
    )
    if entity:
        entity.last_seen_at = datetime.now(UTC)
        entity.confidence = max(entity.confidence, discovered.confidence)
        entity.attributes = {**entity.attributes, **discovered.attributes}
        return entity
    entity = Entity(
        case_id=case_id,
        kind=discovered.kind,
        value=discovered.value,
        normalized_value=normalized,
        label=discovered.label or discovered.value,
        confidence=discovered.confidence,
        attributes=discovered.attributes,
    )
    db.add(entity)
    db.flush()
    return entity


def _store_result(
    db: Session,
    case_id: str,
    investigation_id: str,
    collector_name: str,
    result: CollectorResult,
) -> None:
    for discovered in result.entities:
        _upsert_entity(db, case_id, discovered)

    evidence_ids: list[str] = []
    for item in result.evidence:
        attached_entity = None
        if item.entity_kind and item.entity_value:
            attached_entity = _upsert_entity(
                db,
                case_id,
                DiscoveredEntity(item.entity_kind, item.entity_value, confidence=item.confidence),
            )
        payload = {
            "collector": collector_name,
            "source_url": item.source_url,
            "raw_data": item.raw_data,
            "collected_for": item.entity_value,
        }
        evidence = Evidence(
            case_id=case_id,
            investigation_id=investigation_id,
            entity_id=attached_entity.id if attached_entity else None,
            collector=collector_name,
            title=item.title,
            source_url=item.source_url,
            summary=item.summary,
            raw_data=item.raw_data,
            confidence=item.confidence,
            content_hash=_hash_payload(payload),
        )
        db.add(evidence)
        db.flush()
        evidence_ids.append(evidence.id)

    for item in result.relations:
        source = _upsert_entity(
            db,
            case_id,
            DiscoveredEntity(item.source_kind, item.source_value, confidence=item.confidence),
        )
        target = _upsert_entity(
            db,
            case_id,
            DiscoveredEntity(item.target_kind, item.target_value, confidence=item.confidence),
        )
        relation = db.scalar(
            select(Relation).where(
                Relation.case_id == case_id,
                Relation.source_entity_id == source.id,
                Relation.target_entity_id == target.id,
                Relation.relation_type == item.relation_type,
            )
        )
        if relation:
            relation.confidence = max(relation.confidence, item.confidence)
            relation.evidence_ids = sorted(set(relation.evidence_ids + evidence_ids))
        else:
            db.add(
                Relation(
                    case_id=case_id,
                    source_entity_id=source.id,
                    target_entity_id=target.id,
                    relation_type=item.relation_type,
                    confidence=item.confidence,
                    evidence_ids=evidence_ids,
                )
            )


async def _collect_one(
    semaphore: asyncio.Semaphore,
    collector_name: str,
    seed: Seed,
    client: httpx.AsyncClient,
) -> CollectionOutcome:
    collector = collector_registry[collector_name]
    async with semaphore:
        started_at = datetime.now(UTC)
        started_clock = perf_counter()
        try:
            result = await collector.collect(seed.kind, seed.normalized_value, client)
            return CollectionOutcome(
                collector_name=collector_name,
                seed_id=seed.id,
                started_at=started_at,
                finished_at=datetime.now(UTC),
                duration_ms=(perf_counter() - started_clock) * 1000,
                result=result,
            )
        except Exception as exc:  # one source must not abort an investigation
            return CollectionOutcome(
                collector_name=collector_name,
                seed_id=seed.id,
                started_at=started_at,
                finished_at=datetime.now(UTC),
                duration_ms=(perf_counter() - started_clock) * 1000,
                error=exc,
            )


async def run_investigation(investigation_id: str) -> None:
    settings = get_settings()
    with SessionLocal() as db:
        investigation = db.get(Investigation, investigation_id)
        if not investigation:
            return
        investigation.status = InvestigationStatus.RUNNING
        investigation.started_at = datetime.now(UTC)
        record_audit(db, "investigation.started", investigation.case_id, {"id": investigation_id})
        db.commit()
        case_id = investigation.case_id
        collector_names = investigation.collector_names
        seeds = list(db.scalars(select(Seed).where(Seed.case_id == case_id)))

    errors: list[str] = []
    semaphore = asyncio.Semaphore(settings.collector_concurrency)
    rate_limiter = HostRateLimiter(settings.min_request_interval)
    headers = {"User-Agent": settings.user_agent}
    timeout = httpx.Timeout(settings.request_timeout)
    async with httpx.AsyncClient(
        headers=headers,
        timeout=timeout,
        follow_redirects=True,
        event_hooks={"request": [rate_limiter]},
    ) as client:
        tasks = []
        for seed in seeds:
            for name in collector_names:
                collector = collector_registry[name]
                if seed.kind in collector.supported_kinds:
                    tasks.append(_collect_one(semaphore, name, seed, client))
        results = await asyncio.gather(*tasks)

    with SessionLocal() as db:
        investigation = db.get(Investigation, investigation_id)
        if not investigation:
            return
        for outcome in results:
            collector_result = outcome.result
            error_text = None
            if outcome.error:
                error_text = (
                    f"{outcome.collector_name}: {type(outcome.error).__name__}: {outcome.error}"
                )
                errors.append(error_text)
            db.add(
                CollectorRun(
                    case_id=case_id,
                    investigation_id=investigation_id,
                    seed_id=outcome.seed_id,
                    collector=outcome.collector_name,
                    status=(
                        CollectorRunStatus.ERROR if outcome.error else CollectorRunStatus.SUCCESS
                    ),
                    duration_ms=round(outcome.duration_ms, 3),
                    entity_count=len(collector_result.entities) if collector_result else 0,
                    relation_count=len(collector_result.relations) if collector_result else 0,
                    evidence_count=len(collector_result.evidence) if collector_result else 0,
                    error=error_text,
                    started_at=outcome.started_at,
                    finished_at=outcome.finished_at,
                )
            )
            if outcome.error:
                continue
            if collector_result:
                _store_result(
                    db,
                    case_id,
                    investigation_id,
                    outcome.collector_name,
                    collector_result,
                )

        investigation.finished_at = datetime.now(UTC)
        if not results:
            errors.append("No selected collector supports the case's current seed types")
        investigation.error_summary = "\n".join(errors) or None
        if errors and (not results or len(errors) == len(results)):
            investigation.status = InvestigationStatus.FAILED
        elif errors:
            investigation.status = InvestigationStatus.PARTIAL
        else:
            investigation.status = InvestigationStatus.COMPLETE
        record_audit(
            db,
            "investigation.finished",
            case_id,
            {
                "id": investigation_id,
                "status": investigation.status.value,
                "source_errors": len(errors),
            },
        )
        db.flush()
        snapshot = create_graph_snapshot(db, investigation)
        findings = evaluate_rules(db, case_id, investigation_id)
        record_audit(
            db,
            "graph.snapshot.created",
            case_id,
            {
                "snapshot_id": snapshot.id,
                "graph_hash": snapshot.graph_hash,
                "entities": snapshot.entity_count,
                "relations": snapshot.relation_count,
                "findings": len(findings),
            },
        )
        db.commit()
