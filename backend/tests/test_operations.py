import asyncio
import json
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models import Case, Entity, EntityKind, Monitor, Relation, Seed
from app.services.scheduler import run_due_monitors_once
from tests.test_analysis_api import build_graph


def test_starter_rules_findings_and_deduplication(client: TestClient, db: Session) -> None:
    case_id, entities, evidence = build_graph(client, db)
    second_domain = Entity(
        case_id=case_id,
        kind=EntityKind.DOMAIN,
        value="example.net",
        normalized_value="example.net",
        label="example.net",
        confidence=0.6,
    )
    db.add(second_domain)
    db.flush()
    db.add(
        Relation(
            case_id=case_id,
            source_entity_id=second_domain.id,
            target_entity_id=entities[1].id,
            relation_type="resolves_to",
            confidence=0.7,
            evidence_ids=[evidence.id],
        )
    )
    db.commit()

    rules = client.get(f"/api/cases/{case_id}/rules")
    assert rules.status_code == 200
    assert len(rules.json()) == 5

    first = client.post(f"/api/cases/{case_id}/rules/evaluate")
    assert first.status_code == 200
    assert {item["severity"] for item in first.json()} >= {"high", "low"}
    shared = next(item for item in first.json() if item["title"].startswith("Shared neighbor"))
    assert set(shared["entity_ids"]) == {entities[0].id, entities[1].id, second_domain.id}

    second = client.post(f"/api/cases/{case_id}/rules/evaluate").json()
    repeated = next(item for item in second if item["id"] == shared["id"])
    assert repeated["occurrence_count"] == 2

    updated = client.post(
        f"/api/cases/{case_id}/findings/{shared['id']}/status",
        json={"status": "acknowledged"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "acknowledged"


def test_graph_query_and_saved_query(client: TestClient, db: Session) -> None:
    case_id, entities, _ = build_graph(client, db)
    query = {
        "kinds": ["ip", "organization"],
        "relation_types": ["announced_by"],
        "min_confidence": 0.75,
        "text": None,
        "anchor_entity_id": entities[1].id,
        "max_hops": 1,
        "limit": 50,
    }
    response = client.post(f"/api/cases/{case_id}/query", json=query)
    assert response.status_code == 200
    assert {item["id"] for item in response.json()["entities"]} == {
        entities[1].id,
        entities[2].id,
    }
    assert [item["relation_type"] for item in response.json()["relations"]] == ["announced_by"]

    saved = client.post(
        f"/api/cases/{case_id}/saved-queries",
        json={"name": "Routing ownership", "query": query},
    )
    assert saved.status_code == 201
    replay = client.post(f"/api/cases/{case_id}/saved-queries/{saved.json()['id']}/execute")
    assert replay.status_code == 200
    assert replay.json()["matched_entity_count"] == 2


def test_monitor_creation_and_manual_trigger(client: TestClient, monkeypatch) -> None:
    case = client.post(
        "/api/cases",
        json={"title": "Passive watch", "seeds": [{"kind": "domain", "value": "example.com"}]},
    ).json()
    completed: list[str] = []
    monkeypatch.setattr(
        "app.routes.operations.run_investigation",
        lambda investigation_id: completed.append(investigation_id),
    )
    created = client.post(
        f"/api/cases/{case['id']}/monitors",
        json={
            "name": "Daily offline watch",
            "collectors": ["demo"],
            "interval_minutes": 1440,
            "enabled": True,
        },
    )
    assert created.status_code == 201
    assert created.json()["collector_names"] == ["demo"]

    triggered = client.post(f"/api/cases/{case['id']}/monitors/{created.json()['id']}/run")
    assert triggered.status_code == 202
    assert completed == [triggered.json()["investigation_id"]]


def test_stix_ingest_and_markdown_report(client: TestClient) -> None:
    case = client.post("/api/cases", json={"title": "STIX exchange review"}).json()
    bundle = {
        "type": "bundle",
        "id": "bundle--a4c45678-2a4a-4ec2-9bb1-2461f3c74ed1",
        "objects": [
            {
                "type": "domain-name",
                "id": "domain-name--a4c45678-2a4a-4ec2-9bb1-2461f3c74ed2",
                "value": "exchange.example",
            },
            {
                "type": "ipv4-addr",
                "id": "ipv4-addr--a4c45678-2a4a-4ec2-9bb1-2461f3c74ed3",
                "value": "203.0.113.42",
            },
            {
                "type": "relationship",
                "id": "relationship--a4c45678-2a4a-4ec2-9bb1-2461f3c74ed4",
                "relationship_type": "resolves-to",
                "source_ref": "domain-name--a4c45678-2a4a-4ec2-9bb1-2461f3c74ed2",
                "target_ref": "ipv4-addr--a4c45678-2a4a-4ec2-9bb1-2461f3c74ed3",
                "confidence": 85,
            },
        ],
    }
    imported = client.post(
        f"/api/cases/{case['id']}/import/stix",
        files={"file": ("exchange.json", json.dumps(bundle), "application/json")},
    )
    assert imported.status_code == 200
    assert imported.json() == {
        "entities_created": 2,
        "entities_matched": 0,
        "relations_created": 1,
        "unsupported_objects": 0,
        "warnings": [],
    }
    graph = client.get(f"/api/cases/{case['id']}/graph").json()
    assert {item["kind"] for item in graph["entities"]} == {"domain", "ip"}
    assert graph["relations"][0]["relation_type"] == "resolves_to"

    report = client.get(f"/api/cases/{case['id']}/report.md")
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/markdown")
    assert "# STIX exchange review" in report.text
    assert "## Integrity and limitations" in report.text
    assert "stix-import" in report.text


def test_due_monitor_scheduler_creates_investigation(db: Session, monkeypatch) -> None:
    now = datetime.now(UTC)
    case = Case(title="Scheduled watch")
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
    due = Monitor(
        case_id=case.id,
        name="Due monitor",
        collector_names=["demo"],
        interval_minutes=60,
        next_run_at=now - timedelta(minutes=1),
    )
    future = Monitor(
        case_id=case.id,
        name="Future monitor",
        collector_names=["demo"],
        interval_minutes=60,
        next_run_at=now + timedelta(minutes=30),
    )
    db.add_all([due, future])
    db.commit()

    scheduler_sessions = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    executed: list[str] = []

    async def fake_run(investigation_id: str) -> None:
        executed.append(investigation_id)

    monkeypatch.setattr("app.services.scheduler.SessionLocal", scheduler_sessions)
    monkeypatch.setattr("app.services.scheduler.run_investigation", fake_run)
    investigation_ids = asyncio.run(run_due_monitors_once(now))

    assert len(investigation_ids) == 1
    assert executed == investigation_ids
    db.refresh(due)
    db.refresh(future)
    assert due.last_run_at is not None
    assert due.next_run_at > future.next_run_at
