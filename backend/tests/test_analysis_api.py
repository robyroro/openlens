from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Entity, EntityKind, Evidence, GraphSnapshot, Relation
from app.services.snapshots import diff_snapshots


def build_graph(client: TestClient, db: Session) -> tuple[str, list[Entity], Evidence]:
    case = client.post(
        "/api/cases",
        json={"title": "Advanced analysis", "seeds": [{"kind": "domain", "value": "example.com"}]},
    ).json()
    entities = [
        Entity(
            case_id=case["id"],
            kind=EntityKind.DOMAIN,
            value="example.com",
            normalized_value="example.com",
            label="example.com",
            confidence=1,
        ),
        Entity(
            case_id=case["id"],
            kind=EntityKind.IP,
            value="93.184.216.34",
            normalized_value="93.184.216.34",
            label="93.184.216.34",
            confidence=0.95,
        ),
        Entity(
            case_id=case["id"],
            kind=EntityKind.ORGANIZATION,
            value="Example Org",
            normalized_value="example org",
            label="Example Org",
            confidence=0.8,
        ),
    ]
    db.add_all(entities)
    db.flush()
    evidence = Evidence(
        case_id=case["id"],
        entity_id=entities[0].id,
        collector="fixture",
        title="Fixture observation",
        summary="A test observation",
        raw_data={"value": "example.com"},
        confidence=0.9,
        content_hash="a" * 64,
    )
    db.add(evidence)
    db.flush()
    db.add_all(
        [
            Relation(
                case_id=case["id"],
                source_entity_id=entities[0].id,
                target_entity_id=entities[1].id,
                relation_type="resolves_to",
                confidence=0.95,
                evidence_ids=[evidence.id],
            ),
            Relation(
                case_id=case["id"],
                source_entity_id=entities[1].id,
                target_entity_id=entities[2].id,
                relation_type="announced_by",
                confidence=0.8,
                evidence_ids=[evidence.id],
            ),
        ]
    )
    db.commit()
    return case["id"], entities, evidence


def test_graph_analytics_and_pathfinding(client: TestClient, db: Session) -> None:
    case_id, entities, _ = build_graph(client, db)
    analytics = client.get(f"/api/cases/{case_id}/analytics")
    assert analytics.status_code == 200
    payload = analytics.json()
    assert payload["connected_component_count"] == 1
    assert payload["articulation_entity_ids"] == [entities[1].id]
    assert payload["central_entities"][0]["entity"]["id"] == entities[1].id

    path = client.get(
        f"/api/cases/{case_id}/path",
        params={"source_id": entities[0].id, "target_id": entities[2].id},
    ).json()
    assert path["found"] is True
    assert path["hops"] == 2
    assert path["entity_ids"] == [item.id for item in entities]


def test_notebook_integrity_and_stix_export(client: TestClient, db: Session) -> None:
    case_id, entities, evidence = build_graph(client, db)
    note = client.post(
        f"/api/cases/{case_id}/notes",
        json={"title": "Ownership finding", "body": "Registration and routing agree."},
    )
    assert note.status_code == 201
    assertion = client.post(
        f"/api/cases/{case_id}/assertions",
        json={
            "subject_entity_id": entities[0].id,
            "predicate": "associated_with",
            "object_entity_id": entities[2].id,
            "status": "confirmed",
            "confidence": 0.9,
            "rationale": "Two independent public observations.",
            "evidence_ids": [evidence.id],
        },
    )
    assert assertion.status_code == 201

    manifest = client.get(f"/api/cases/{case_id}/integrity").json()
    assert manifest["algorithm"] == "sha256-merkle-tree"
    assert manifest["evidence_count"] == 1
    assert len(manifest["root_hash"]) == 64

    response = client.get(f"/api/cases/{case_id}/export.stix.json")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/stix+json")
    object_types = {item["type"] for item in response.json()["objects"]}
    assert {
        "domain-name",
        "ipv4-addr",
        "identity",
        "relationship",
        "note",
        "opinion",
    } <= object_types


def test_snapshot_diff_reports_graph_change(db: Session) -> None:
    now = datetime.now(UTC)
    older = GraphSnapshot(
        case_id="case",
        investigation_id="old",
        entity_count=2,
        relation_count=1,
        evidence_count=1,
        entity_ids=["a", "b"],
        relation_ids=["r1"],
        graph_hash="a" * 64,
        created_at=now - timedelta(hours=1),
    )
    newer = GraphSnapshot(
        case_id="case",
        investigation_id="new",
        entity_count=3,
        relation_count=2,
        evidence_count=4,
        entity_ids=["a", "b", "c"],
        relation_ids=["r1", "r2"],
        graph_hash="b" * 64,
        created_at=now,
    )
    result = diff_snapshots(older, newer)
    assert result["added_entity_ids"] == ["c"]
    assert result["entity_delta"] == 1
    assert result["evidence_delta"] == 3
