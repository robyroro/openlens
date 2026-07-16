import hashlib
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Entity, Evidence, GraphSnapshot, Investigation, Relation


def create_graph_snapshot(db: Session, investigation: Investigation) -> GraphSnapshot:
    existing = db.scalar(
        select(GraphSnapshot).where(GraphSnapshot.investigation_id == investigation.id)
    )
    if existing:
        return existing
    entity_ids = sorted(
        db.scalars(select(Entity.id).where(Entity.case_id == investigation.case_id))
    )
    relation_ids = sorted(
        db.scalars(select(Relation.id).where(Relation.case_id == investigation.case_id))
    )
    evidence_count = (
        db.scalar(select(func.count()).where(Evidence.case_id == investigation.case_id)) or 0
    )
    canonical = json.dumps(
        {
            "entity_ids": entity_ids,
            "relation_ids": relation_ids,
            "evidence_count": evidence_count,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    snapshot = GraphSnapshot(
        case_id=investigation.case_id,
        investigation_id=investigation.id,
        entity_count=len(entity_ids),
        relation_count=len(relation_ids),
        evidence_count=evidence_count,
        entity_ids=entity_ids,
        relation_ids=relation_ids,
        graph_hash=hashlib.sha256(canonical.encode()).hexdigest(),
    )
    db.add(snapshot)
    db.flush()
    return snapshot


def diff_snapshots(older: GraphSnapshot, newer: GraphSnapshot) -> dict:
    older_entities, newer_entities = set(older.entity_ids), set(newer.entity_ids)
    older_relations, newer_relations = set(older.relation_ids), set(newer.relation_ids)
    return {
        "older_snapshot_id": older.id,
        "newer_snapshot_id": newer.id,
        "added_entity_ids": sorted(newer_entities - older_entities),
        "removed_entity_ids": sorted(older_entities - newer_entities),
        "added_relation_ids": sorted(newer_relations - older_relations),
        "removed_relation_ids": sorted(older_relations - newer_relations),
        "entity_delta": newer.entity_count - older.entity_count,
        "relation_delta": newer.relation_count - older.relation_count,
        "evidence_delta": newer.evidence_count - older.evidence_count,
    }
