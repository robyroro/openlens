import asyncio
from unittest.mock import patch

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Case,
    CollectorRun,
    Entity,
    EntityKind,
    Evidence,
    GraphSnapshot,
    Investigation,
    InvestigationStatus,
    Relation,
    Seed,
)
from app.services import pipeline


def test_demo_pipeline_materializes_evidence_graph(db: Session, monkeypatch) -> None:
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    monkeypatch.setattr(pipeline, "SessionLocal", factory)
    case = Case(title="Pipeline test")
    db.add(case)
    db.flush()
    db.add(
        Seed(
            case_id=case.id,
            kind=EntityKind.DOMAIN,
            value="example.com",
            normalized_value="example.com",
        )
    )
    investigation = Investigation(case_id=case.id, collector_names=["demo"])
    db.add(investigation)
    db.commit()

    asyncio.run(pipeline.run_investigation(investigation.id))
    db.expire_all()

    completed = db.get(Investigation, investigation.id)
    assert completed is not None
    assert completed.status == InvestigationStatus.COMPLETE
    assert db.scalar(select(func.count()).select_from(Entity)) == 5
    assert db.scalar(select(func.count()).select_from(Relation)) == 4
    evidence = db.scalar(select(Evidence))
    assert evidence is not None
    assert len(evidence.content_hash) == 64
    assert db.scalar(select(func.count()).select_from(CollectorRun)) == 1
    snapshot = db.scalar(select(GraphSnapshot))
    assert snapshot is not None
    assert snapshot.entity_count == 5
    assert len(snapshot.graph_hash) == 64


def test_host_rate_limiter_tracks_hosts_independently() -> None:
    limiter = pipeline.HostRateLimiter(0.5)

    async def run() -> None:
        with patch("app.services.pipeline.monotonic", side_effect=[10.0, 10.0, 10.1, 10.5]):
            await limiter(httpx.Request("GET", "https://one.example/a"))
            await limiter(httpx.Request("GET", "https://two.example/a"))

    asyncio.run(run())
    assert limiter._last_request == {"one.example": 10.0, "two.example": 10.5}
