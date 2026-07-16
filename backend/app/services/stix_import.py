import hashlib
import ipaddress
import json
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entity, EntityKind, Evidence, Relation
from ..normalization import normalize_value


def _object_to_entity(item: dict) -> tuple[EntityKind, str, str] | None:
    type_name = item.get("type")
    value = item.get("value")
    if type_name == "domain-name" and value:
        return EntityKind.DOMAIN, str(value), str(value)
    if type_name in {"ipv4-addr", "ipv6-addr"} and value:
        ipaddress.ip_address(str(value))
        return EntityKind.IP, str(value), str(value)
    if type_name == "email-addr" and value:
        return EntityKind.EMAIL, str(value), str(value)
    if type_name == "url" and value:
        return EntityKind.URL, str(value), str(value)
    if type_name == "user-account" and item.get("user_id"):
        return EntityKind.USERNAME, str(item["user_id"]), str(item["user_id"])
    if type_name == "identity" and item.get("name"):
        kind = (
            EntityKind.PERSON
            if item.get("identity_class") == "individual"
            else EntityKind.ORGANIZATION
        )
        return kind, str(item["name"]), str(item["name"])
    if type_name == "x509-certificate":
        hashes = item.get("hashes", {})
        value = hashes.get("SHA-256") or item.get("serial_number")
        if value:
            display = f"sha256:{value}" if hashes.get("SHA-256") else str(value)
            return EntityKind.CERTIFICATE, display, f"Certificate {str(value)[:20]}"
    if type_name == "x-openlens-entity" and item.get("x_openlens_value"):
        try:
            kind = EntityKind(item.get("x_openlens_kind", "other"))
        except ValueError:
            kind = EntityKind.OTHER
        return (
            kind,
            str(item["x_openlens_value"]),
            str(item.get("name") or item["x_openlens_value"]),
        )
    return None


def _upsert_imported_entity(
    db: Session, case_id: str, kind: EntityKind, value: str, label: str, stix_id: str
) -> tuple[Entity, bool]:
    normalized = normalize_value(kind, value)
    entity = db.scalar(
        select(Entity).where(
            Entity.case_id == case_id,
            Entity.kind == kind,
            Entity.normalized_value == normalized,
        )
    )
    if entity:
        entity.attributes = {**entity.attributes, "stix_id": stix_id, "imported": True}
        return entity, False
    entity = Entity(
        case_id=case_id,
        kind=kind,
        value=value,
        normalized_value=normalized,
        label=label,
        confidence=0.75,
        attributes={"stix_id": stix_id, "imported": True},
    )
    db.add(entity)
    db.flush()
    return entity, True


def import_stix_bundle(db: Session, case_id: str, bundle: dict, filename: str) -> dict:
    if bundle.get("type") != "bundle" or not isinstance(bundle.get("objects"), list):
        raise ValueError("Expected a STIX bundle with an objects array")
    objects = bundle["objects"]
    if len(objects) > 20_000:
        raise ValueError("STIX bundle exceeds the 20,000 object limit")
    stix_to_entity: dict[str, Entity] = {}
    created_count = matched_count = unsupported = 0
    warnings: list[str] = []
    relationships: list[dict] = []
    object_types = Counter()
    for item in objects:
        if not isinstance(item, dict):
            unsupported += 1
            continue
        object_types[str(item.get("type", "unknown"))] += 1
        if item.get("type") == "relationship":
            relationships.append(item)
            continue
        try:
            converted = _object_to_entity(item)
            if not converted or not item.get("id"):
                unsupported += 1
                continue
            kind, value, label = converted
            entity, created = _upsert_imported_entity(
                db, case_id, kind, value, label, str(item["id"])
            )
            stix_to_entity[str(item["id"])] = entity
            created_count += int(created)
            matched_count += int(not created)
        except (ValueError, TypeError) as exc:
            unsupported += 1
            warnings.append(f"Skipped {item.get('id', 'unknown object')}: {exc}")

    summary = {
        "bundle_id": bundle.get("id"),
        "filename": filename,
        "object_count": len(objects),
        "object_types": dict(sorted(object_types.items())),
        "unsupported_objects": unsupported,
    }
    content_hash = hashlib.sha256(
        json.dumps(bundle, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    evidence = Evidence(
        case_id=case_id,
        collector="stix-import",
        title=f"Imported STIX bundle: {filename}",
        summary=f"Imported {created_count + matched_count} entity objects from a STIX 2.1 bundle.",
        raw_data=summary,
        confidence=0.75,
        content_hash=content_hash,
    )
    db.add(evidence)
    db.flush()

    relation_count = 0
    for item in relationships:
        source = stix_to_entity.get(str(item.get("source_ref")))
        target = stix_to_entity.get(str(item.get("target_ref")))
        if not source or not target:
            unsupported += 1
            warnings.append(
                f"Skipped relationship {item.get('id', 'unknown')}: unresolved reference"
            )
            continue
        relation_type = str(
            item.get("x_openlens_relation_type") or item.get("relationship_type") or "related_to"
        )
        relation_type = relation_type.replace("-", "_")[:100]
        existing = db.scalar(
            select(Relation).where(
                Relation.case_id == case_id,
                Relation.source_entity_id == source.id,
                Relation.target_entity_id == target.id,
                Relation.relation_type == relation_type,
            )
        )
        if existing:
            existing.evidence_ids = sorted(set(existing.evidence_ids + [evidence.id]))
            continue
        confidence = float(item.get("confidence", 75)) / 100
        db.add(
            Relation(
                case_id=case_id,
                source_entity_id=source.id,
                target_entity_id=target.id,
                relation_type=relation_type,
                confidence=min(max(confidence, 0), 1),
                evidence_ids=[evidence.id],
            )
        )
        relation_count += 1
    db.flush()
    return {
        "entities_created": created_count,
        "entities_matched": matched_count,
        "relations_created": relation_count,
        "unsupported_objects": unsupported,
        "warnings": warnings[:100],
    }
