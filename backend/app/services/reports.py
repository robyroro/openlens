from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AnalystAssertion, AnalystNote, Case, Entity, Evidence, Finding, Relation
from .graph_analysis import analyze_graph
from .interchange import integrity_manifest


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def generate_markdown_report(db: Session, case_id: str) -> str:
    case = db.get(Case, case_id)
    if not case:
        raise ValueError("Case not found")
    entities = list(db.scalars(select(Entity).where(Entity.case_id == case_id)))
    relations = list(db.scalars(select(Relation).where(Relation.case_id == case_id)))
    evidence = list(
        db.scalars(
            select(Evidence)
            .where(Evidence.case_id == case_id)
            .order_by(Evidence.collected_at.desc())
        )
    )
    findings = list(db.scalars(select(Finding).where(Finding.case_id == case_id)))
    severity_rank = {"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}
    findings.sort(key=lambda item: (-severity_rank[item.severity.value], -item.occurrence_count))
    notes = list(db.scalars(select(AnalystNote).where(AnalystNote.case_id == case_id)))
    assertions = list(
        db.scalars(select(AnalystAssertion).where(AnalystAssertion.case_id == case_id))
    )
    analytics = analyze_graph(db, case_id)
    manifest = integrity_manifest(db, case_id)
    kind_counts = Counter(item.kind.value for item in entities)
    lines = [
        f"# {_cell(case.title)}",
        "",
        f"**Case ID:** `{case.id}`  ",
        f"**Status:** {case.status.value}  ",
        f"**Scope tags:** {', '.join(case.tags) or 'None'}  ",
        "",
        "## Executive summary",
        "",
        case.description or "No research question was recorded.",
        "",
        f"OpenLens correlated **{len(entities)} entities**, **{len(relations)} relationships**, "
        f"and **{len(evidence)} evidence records** across "
        f"**{analytics['connected_component_count']} connected components**. "
        f"The graph contains **{len(analytics['articulation_entity_ids'])} bridge nodes** and "
        f"{len(findings)} automated findings requiring analyst disposition.",
        "",
        "## Automated findings",
        "",
    ]
    if findings:
        lines.extend(["| Severity | Finding | Status | Occurrences |", "|---|---|---|---:|"])
        lines.extend(
            f"| {item.severity.value.upper()} | {_cell(item.title)} | "
            f"{item.status.value} | {item.occurrence_count} |"
            for item in findings
        )
    else:
        lines.append("No automated findings were generated.")
    lines.extend(["", "## Graph composition", "", "| Entity type | Count |", "|---|---:|"])
    lines.extend(f"| {kind} | {count} |" for kind, count in sorted(kind_counts.items()))
    lines.extend(
        [
            "",
            "### Central entities",
            "",
            "| Entity | Kind | Degree | PageRank |",
            "|---|---|---:|---:|",
        ]
    )
    lines.extend(
        f"| {_cell(item['entity'].label)} | {item['entity'].kind.value} | "
        f"{item['degree']} | {item['pagerank']:.4f} |"
        for item in analytics["central_entities"]
    )
    lines.extend(["", "## Analyst assertions", ""])
    if assertions:
        entity_map = {item.id: item.label for item in entities}
        lines.extend(
            f"- **{item.status.value.upper()} ({item.confidence:.0%})** — "
            f"{_cell(entity_map.get(item.subject_entity_id, item.subject_entity_id))} "
            f"{item.predicate.replace('_', ' ')} "
            f"{_cell(entity_map.get(item.object_entity_id, item.object_value or 'unknown'))}. "
            f"{_cell(item.rationale)}"
            for item in assertions
        )
    else:
        lines.append("No analyst assertions were recorded.")
    lines.extend(["", "## Analyst notes", ""])
    if notes:
        for note in notes:
            lines.extend([f"### {_cell(note.title)}", "", note.body, ""])
    else:
        lines.append("No analyst notes were recorded.")
    lines.extend(
        [
            "",
            "## Evidence register",
            "",
            "| Collected | Source | Observation | Confidence | SHA-256 |",
            "|---|---|---|---:|---|",
        ]
    )
    lines.extend(
        f"| {item.collected_at.isoformat()} | {_cell(item.collector)} | {_cell(item.title)} | "
        f"{item.confidence:.0%} | `{item.content_hash[:16]}…` |"
        for item in evidence[:250]
    )
    lines.extend(
        [
            "",
            "## Integrity and limitations",
            "",
            f"Evidence manifest root: `{manifest['root_hash']}` "
            f"({manifest['evidence_count']} SHA-256 Merkle leaves).",
            "",
            "This report summarizes public-source observations and analyst judgments. "
            "Association does not establish attribution or ownership. Revalidate volatile "
            "network records before acting on them.",
            "",
            "---",
            "Generated by OpenLens v0.3.",
        ]
    )
    return "\n".join(lines)
