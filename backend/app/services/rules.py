import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    CollectorRun,
    CollectorRunStatus,
    DetectionRule,
    DetectionRuleType,
    DetectionSeverity,
    Entity,
    EntityKind,
    Finding,
    GraphSnapshot,
    Relation,
)


@dataclass(slots=True)
class FindingCandidate:
    title: str
    description: str
    entity_ids: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    context: dict = field(default_factory=dict)
    stable_key: str = ""


STARTER_RULES = [
    {
        "name": "Infrastructure convergence",
        "description": "Highlights entities connected to four or more graph neighbors.",
        "rule_type": DetectionRuleType.HIGH_DEGREE,
        "config": {"min_degree": 4},
        "severity": DetectionSeverity.MEDIUM,
    },
    {
        "name": "Low-confidence pivot",
        "description": "Surfaces entities below the confidence threshold for analyst review.",
        "rule_type": DetectionRuleType.LOW_CONFIDENCE,
        "config": {"max_confidence": 0.65},
        "severity": DetectionSeverity.LOW,
    },
    {
        "name": "Collector failure",
        "description": "Alerts when one or more selected public sources fail.",
        "rule_type": DetectionRuleType.COLLECTOR_ERRORS,
        "config": {"min_errors": 1},
        "severity": DetectionSeverity.HIGH,
    },
    {
        "name": "Material graph expansion",
        "description": "Detects two or more entities added since the previous snapshot.",
        "rule_type": DetectionRuleType.NEW_ENTITIES,
        "config": {"min_new": 2},
        "severity": DetectionSeverity.MEDIUM,
    },
    {
        "name": "Shared infrastructure neighbor",
        "description": "Finds infrastructure nodes shared by two or more domain neighbors.",
        "rule_type": DetectionRuleType.SHARED_NEIGHBOR,
        "config": {"min_neighbors": 2, "neighbor_kind": "domain"},
        "severity": DetectionSeverity.HIGH,
    },
]


def ensure_starter_rules(db: Session, case_id: str) -> list[DetectionRule]:
    existing_types = set(
        db.scalars(select(DetectionRule.rule_type).where(DetectionRule.case_id == case_id))
    )
    created = []
    for definition in STARTER_RULES:
        if definition["rule_type"] in existing_types:
            continue
        rule = DetectionRule(case_id=case_id, **definition)
        db.add(rule)
        created.append(rule)
    db.flush()
    return created


def validate_rule_config(rule_type: DetectionRuleType, config: dict) -> dict:
    clean = dict(config)
    if rule_type == DetectionRuleType.HIGH_DEGREE:
        clean["min_degree"] = min(max(int(clean.get("min_degree", 4)), 1), 10_000)
        if clean.get("kind"):
            clean["kind"] = EntityKind(clean["kind"]).value
    elif rule_type == DetectionRuleType.LOW_CONFIDENCE:
        clean["max_confidence"] = min(max(float(clean.get("max_confidence", 0.65)), 0), 1)
    elif rule_type == DetectionRuleType.COLLECTOR_ERRORS:
        clean["min_errors"] = min(max(int(clean.get("min_errors", 1)), 1), 1_000)
    elif rule_type == DetectionRuleType.NEW_ENTITIES:
        clean["min_new"] = min(max(int(clean.get("min_new", 1)), 1), 10_000)
    elif rule_type == DetectionRuleType.SHARED_NEIGHBOR:
        clean["min_neighbors"] = min(max(int(clean.get("min_neighbors", 2)), 2), 10_000)
        clean["neighbor_kind"] = EntityKind(clean.get("neighbor_kind", "domain")).value
    return clean


def _graph_context(
    db: Session, case_id: str
) -> tuple[list[Entity], list[Relation], dict[str, list[str]], dict[str, list[str]]]:
    entities = list(db.scalars(select(Entity).where(Entity.case_id == case_id)))
    relations = list(db.scalars(select(Relation).where(Relation.case_id == case_id)))
    adjacency: dict[str, list[str]] = defaultdict(list)
    evidence: dict[str, list[str]] = defaultdict(list)
    for relation in relations:
        adjacency[relation.source_entity_id].append(relation.target_entity_id)
        adjacency[relation.target_entity_id].append(relation.source_entity_id)
        evidence[relation.source_entity_id].extend(relation.evidence_ids)
        evidence[relation.target_entity_id].extend(relation.evidence_ids)
    return entities, relations, adjacency, evidence


def _evaluate_rule(
    db: Session,
    rule: DetectionRule,
    entities: list[Entity],
    adjacency: dict[str, list[str]],
    evidence: dict[str, list[str]],
    investigation_id: str | None,
) -> list[FindingCandidate]:
    config = validate_rule_config(rule.rule_type, rule.config)
    entity_by_id = {item.id: item for item in entities}
    output: list[FindingCandidate] = []
    if rule.rule_type == DetectionRuleType.HIGH_DEGREE:
        for entity in entities:
            degree = len(set(adjacency[entity.id]))
            if degree < config["min_degree"] or (
                config.get("kind") and entity.kind.value != config["kind"]
            ):
                continue
            output.append(
                FindingCandidate(
                    title=f"High-connectivity entity: {entity.label}",
                    description=f"The entity has {degree} distinct graph neighbors.",
                    entity_ids=[entity.id],
                    evidence_ids=sorted(set(evidence[entity.id])),
                    context={"degree": degree, "threshold": config["min_degree"]},
                    stable_key=entity.id,
                )
            )
    elif rule.rule_type == DetectionRuleType.LOW_CONFIDENCE:
        for entity in entities:
            if entity.confidence > config["max_confidence"]:
                continue
            output.append(
                FindingCandidate(
                    title=f"Low-confidence pivot: {entity.label}",
                    description="This entity falls below the configured confidence threshold.",
                    entity_ids=[entity.id],
                    evidence_ids=sorted(set(evidence[entity.id])),
                    context={
                        "confidence": entity.confidence,
                        "threshold": config["max_confidence"],
                    },
                    stable_key=entity.id,
                )
            )
    elif rule.rule_type == DetectionRuleType.COLLECTOR_ERRORS and investigation_id:
        runs = list(
            db.scalars(
                select(CollectorRun).where(
                    CollectorRun.investigation_id == investigation_id,
                    CollectorRun.status == CollectorRunStatus.ERROR,
                )
            )
        )
        for collector, count in Counter(item.collector for item in runs).items():
            if count >= config["min_errors"]:
                output.append(
                    FindingCandidate(
                        title=f"Collector degradation: {collector}",
                        description=f"{count} collection attempts failed in this investigation.",
                        context={"collector": collector, "error_count": count},
                        stable_key=collector,
                    )
                )
    elif rule.rule_type == DetectionRuleType.NEW_ENTITIES:
        snapshots = list(
            db.scalars(
                select(GraphSnapshot)
                .where(GraphSnapshot.case_id == rule.case_id)
                .order_by(GraphSnapshot.created_at.desc())
                .limit(2)
            )
        )
        if len(snapshots) >= 2:
            added = sorted(set(snapshots[0].entity_ids) - set(snapshots[1].entity_ids))
            if len(added) >= config["min_new"]:
                output.append(
                    FindingCandidate(
                        title=f"Graph expanded by {len(added)} entities",
                        description="The latest collection materially expanded the known graph.",
                        entity_ids=added,
                        context={"new_entity_count": len(added)},
                        stable_key=snapshots[0].id,
                    )
                )
    elif rule.rule_type == DetectionRuleType.SHARED_NEIGHBOR:
        for entity in entities:
            neighbors = {
                neighbor
                for neighbor in adjacency[entity.id]
                if entity_by_id[neighbor].kind.value == config["neighbor_kind"]
            }
            if len(neighbors) < config["min_neighbors"]:
                continue
            related = sorted(neighbors | {entity.id})
            output.append(
                FindingCandidate(
                    title=f"Shared neighbor: {entity.label}",
                    description=(
                        f"This entity connects {len(neighbors)} distinct "
                        f"{config['neighbor_kind']} entities."
                    ),
                    entity_ids=related,
                    evidence_ids=sorted(set(evidence[entity.id])),
                    context={
                        "neighbor_count": len(neighbors),
                        "neighbor_kind": config["neighbor_kind"],
                    },
                    stable_key=entity.id,
                )
            )
    return output


def evaluate_rules(db: Session, case_id: str, investigation_id: str | None = None) -> list[Finding]:
    rules = list(
        db.scalars(
            select(DetectionRule).where(
                DetectionRule.case_id == case_id, DetectionRule.enabled.is_(True)
            )
        )
    )
    entities, _, adjacency, evidence = _graph_context(db, case_id)
    findings: list[Finding] = []
    for rule in rules:
        for candidate in _evaluate_rule(db, rule, entities, adjacency, evidence, investigation_id):
            fingerprint_source = json.dumps(
                {
                    "rule": rule.id,
                    "entities": sorted(candidate.entity_ids),
                    "stable_key": candidate.stable_key,
                },
                sort_keys=True,
            )
            fingerprint = hashlib.sha256(fingerprint_source.encode()).hexdigest()
            finding = db.scalar(
                select(Finding).where(
                    Finding.case_id == case_id, Finding.fingerprint == fingerprint
                )
            )
            if finding:
                finding.last_seen_at = datetime.now(UTC)
                finding.occurrence_count += 1
                finding.context = candidate.context
                finding.evidence_ids = sorted(set(finding.evidence_ids + candidate.evidence_ids))
            else:
                finding = Finding(
                    case_id=case_id,
                    investigation_id=investigation_id,
                    rule_id=rule.id,
                    fingerprint=fingerprint,
                    title=candidate.title,
                    description=candidate.description,
                    severity=rule.severity,
                    entity_ids=candidate.entity_ids,
                    evidence_ids=candidate.evidence_ids,
                    context=candidate.context,
                )
                db.add(finding)
            findings.append(finding)
    db.flush()
    return findings
