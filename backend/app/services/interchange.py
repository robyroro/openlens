import hashlib
import ipaddress
import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AnalystAssertion, AnalystNote, Entity, EntityKind, Evidence, Relation


def integrity_manifest(db: Session, case_id: str) -> dict:
    evidence = list(
        db.scalars(select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.id))
    )
    leaves = [
        {
            "evidence_id": item.id,
            "content_hash": item.content_hash,
            "leaf_hash": hashlib.sha256(f"{item.id}:{item.content_hash}".encode()).hexdigest(),
        }
        for item in evidence
    ]
    layer = [item["leaf_hash"] for item in leaves]
    if not layer:
        root = hashlib.sha256(b"").hexdigest()
    else:
        while len(layer) > 1:
            if len(layer) % 2:
                layer.append(layer[-1])
            layer = [
                hashlib.sha256(f"{layer[index]}{layer[index + 1]}".encode()).hexdigest()
                for index in range(0, len(layer), 2)
            ]
        root = layer[0]
    return {
        "format": "openlens.integrity-manifest.v1",
        "algorithm": "sha256-merkle-tree",
        "case_id": case_id,
        "generated_at": datetime.now(UTC),
        "evidence_count": len(leaves),
        "root_hash": root,
        "leaves": leaves,
    }


def _stix_id(type_name: str, stable_value: str) -> str:
    return f"{type_name}--{uuid.uuid5(uuid.NAMESPACE_URL, stable_value)}"


def _stix_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _stix_entity(entity: Entity) -> dict:
    stable = f"openlens:{entity.kind.value}:{entity.normalized_value}"
    base = {"spec_version": "2.1"}
    if entity.kind in {EntityKind.DOMAIN, EntityKind.NAMESERVER}:
        return {
            **base,
            "type": "domain-name",
            "id": _stix_id("domain-name", stable),
            "value": entity.normalized_value,
            **({"x_openlens_role": "nameserver"} if entity.kind == EntityKind.NAMESERVER else {}),
        }
    if entity.kind == EntityKind.IP:
        type_name = (
            "ipv4-addr"
            if ipaddress.ip_address(entity.normalized_value).version == 4
            else "ipv6-addr"
        )
        return {
            **base,
            "type": type_name,
            "id": _stix_id(type_name, stable),
            "value": entity.normalized_value,
        }
    if entity.kind == EntityKind.EMAIL:
        return {
            **base,
            "type": "email-addr",
            "id": _stix_id("email-addr", stable),
            "value": entity.normalized_value,
        }
    if entity.kind == EntityKind.URL:
        return {
            **base,
            "type": "url",
            "id": _stix_id("url", stable),
            "value": entity.normalized_value,
        }
    if entity.kind == EntityKind.USERNAME:
        return {
            **base,
            "type": "user-account",
            "id": _stix_id("user-account", stable),
            "user_id": entity.normalized_value,
            "account_type": "unknown",
        }
    timestamp = _stix_timestamp(entity.first_seen_at)
    if entity.kind in {EntityKind.ORGANIZATION, EntityKind.PERSON}:
        return {
            **base,
            "type": "identity",
            "id": _stix_id("identity", stable),
            "created": timestamp,
            "modified": timestamp,
            "name": entity.label,
            "identity_class": "organization"
            if entity.kind == EntityKind.ORGANIZATION
            else "individual",
        }
    return {
        **base,
        "type": "x-openlens-entity",
        "id": _stix_id("x-openlens-entity", stable),
        "created": timestamp,
        "modified": timestamp,
        "name": entity.label,
        "x_openlens_kind": entity.kind.value,
        "x_openlens_value": entity.value,
    }


def stix_bundle(db: Session, case_id: str) -> dict:
    entities = list(db.scalars(select(Entity).where(Entity.case_id == case_id)))
    relations = list(db.scalars(select(Relation).where(Relation.case_id == case_id)))
    notes = list(db.scalars(select(AnalystNote).where(AnalystNote.case_id == case_id)))
    assertions = list(
        db.scalars(select(AnalystAssertion).where(AnalystAssertion.case_id == case_id))
    )
    objects = [_stix_entity(item) for item in entities]
    refs = {entity.id: obj["id"] for entity, obj in zip(entities, objects, strict=True)}
    relation_types = {"resolves_to": "resolves-to"}
    for relation in relations:
        if relation.source_entity_id not in refs or relation.target_entity_id not in refs:
            continue
        timestamp = _stix_timestamp(relation.first_seen_at)
        objects.append(
            {
                "type": "relationship",
                "spec_version": "2.1",
                "id": _stix_id("relationship", f"openlens:relation:{relation.id}"),
                "created": timestamp,
                "modified": timestamp,
                "relationship_type": relation_types.get(relation.relation_type, "related-to"),
                "source_ref": refs[relation.source_entity_id],
                "target_ref": refs[relation.target_entity_id],
                "confidence": round(relation.confidence * 100),
                "x_openlens_relation_type": relation.relation_type,
                "x_openlens_evidence_ids": relation.evidence_ids,
            }
        )
    all_refs = sorted(refs.values())
    for note in notes:
        objects.append(
            {
                "type": "note",
                "spec_version": "2.1",
                "id": _stix_id("note", f"openlens:note:{note.id}"),
                "created": _stix_timestamp(note.created_at),
                "modified": _stix_timestamp(note.updated_at),
                "abstract": note.title,
                "content": note.body,
                "authors": [note.author],
                "object_refs": all_refs,
            }
        )
    opinions = {
        "confirmed": "strongly-agree",
        "hypothesis": "neutral",
        "rejected": "strongly-disagree",
    }
    for assertion in assertions:
        object_refs = [refs[assertion.subject_entity_id]]
        if assertion.object_entity_id and assertion.object_entity_id in refs:
            object_refs.append(refs[assertion.object_entity_id])
        timestamp = _stix_timestamp(assertion.created_at)
        objects.append(
            {
                "type": "opinion",
                "spec_version": "2.1",
                "id": _stix_id("opinion", f"openlens:assertion:{assertion.id}"),
                "created": timestamp,
                "modified": timestamp,
                "opinion": opinions[assertion.status.value],
                "explanation": assertion.rationale or assertion.predicate,
                "authors": [assertion.author],
                "object_refs": object_refs,
                "x_openlens_predicate": assertion.predicate,
                "x_openlens_object_value": assertion.object_value,
                "x_openlens_confidence": assertion.confidence,
            }
        )
    bundle = {
        "type": "bundle",
        "id": _stix_id("bundle", f"openlens:case:{case_id}"),
        "objects": objects,
    }
    json.dumps(bundle)  # guarantee that every extension value is serializable
    return bundle
