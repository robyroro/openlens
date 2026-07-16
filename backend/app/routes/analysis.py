import json
from collections import defaultdict
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    AnalystAssertion,
    AnalystNote,
    Case,
    CollectorRun,
    CollectorRunStatus,
    Entity,
    Evidence,
    GraphSnapshot,
)
from ..schemas import (
    AnalystAssertionCreate,
    AnalystAssertionRead,
    AnalystNoteCreate,
    AnalystNoteRead,
    CollectorRunRead,
    GraphAnalytics,
    GraphPath,
    GraphSnapshotRead,
    IntegrityManifest,
    SnapshotDiff,
    SourceHealth,
)
from ..services.audit import record_audit
from ..services.graph_analysis import analyze_graph, shortest_path
from ..services.interchange import integrity_manifest, stix_bundle
from ..services.snapshots import diff_snapshots

router = APIRouter(prefix="/cases", tags=["analysis"])
DB = Annotated[Session, Depends(get_db)]


def _require_case(db: Session, case_id: str) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


def _require_case_entity(db: Session, case_id: str, entity_id: str) -> Entity:
    entity = db.get(Entity, entity_id)
    if not entity or entity.case_id != case_id:
        raise HTTPException(status_code=422, detail=f"Entity {entity_id} is not in this case")
    return entity


@router.get("/{case_id}/analytics", response_model=GraphAnalytics)
def graph_analytics(case_id: str, db: DB) -> dict:
    _require_case(db, case_id)
    return analyze_graph(db, case_id)


@router.get("/{case_id}/path", response_model=GraphPath)
def graph_path(
    case_id: str,
    db: DB,
    source_id: Annotated[str, Query(min_length=36, max_length=36)],
    target_id: Annotated[str, Query(min_length=36, max_length=36)],
) -> dict:
    _require_case(db, case_id)
    _require_case_entity(db, case_id, source_id)
    _require_case_entity(db, case_id, target_id)
    return shortest_path(db, case_id, source_id, target_id)


@router.get("/{case_id}/collector-runs", response_model=list[CollectorRunRead])
def collector_runs(
    case_id: str,
    db: DB,
    limit: Annotated[int, Query(ge=1, le=1_000)] = 200,
) -> list[CollectorRun]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(CollectorRun)
            .where(CollectorRun.case_id == case_id)
            .order_by(CollectorRun.started_at.desc())
            .limit(limit)
        )
    )


@router.get("/{case_id}/source-health", response_model=list[SourceHealth])
def source_health(case_id: str, db: DB) -> list[SourceHealth]:
    runs = collector_runs(case_id, db, limit=1_000)
    grouped: dict[str, list[CollectorRun]] = defaultdict(list)
    for run in runs:
        grouped[run.collector].append(run)
    output = []
    for collector, items in sorted(grouped.items()):
        successes = sum(item.status == CollectorRunStatus.SUCCESS for item in items)
        failures = len(items) - successes
        last_error = next((item.error for item in items if item.error), None)
        output.append(
            SourceHealth(
                collector=collector,
                total_runs=len(items),
                successful_runs=successes,
                failed_runs=failures,
                success_rate=round(successes / len(items), 4),
                average_duration_ms=round(sum(item.duration_ms for item in items) / len(items), 3),
                last_run_at=max(item.finished_at for item in items),
                last_error=last_error,
            )
        )
    return output


@router.get("/{case_id}/notes", response_model=list[AnalystNoteRead])
def list_notes(case_id: str, db: DB) -> list[AnalystNote]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(AnalystNote)
            .where(AnalystNote.case_id == case_id)
            .order_by(AnalystNote.updated_at.desc())
        )
    )


@router.post(
    "/{case_id}/notes",
    response_model=AnalystNoteRead,
    status_code=status.HTTP_201_CREATED,
)
def create_note(case_id: str, payload: AnalystNoteCreate, db: DB) -> AnalystNote:
    case = _require_case(db, case_id)
    note = AnalystNote(
        case_id=case_id,
        title=payload.title.strip(),
        body=payload.body.strip(),
        tags=sorted({item.strip().lower() for item in payload.tags if item.strip()}),
    )
    case.updated_at = datetime.now(UTC)
    db.add(note)
    db.flush()
    record_audit(db, "analyst.note.created", case_id, {"note_id": note.id})
    db.commit()
    db.refresh(note)
    return note


@router.get("/{case_id}/assertions", response_model=list[AnalystAssertionRead])
def list_assertions(case_id: str, db: DB) -> list[AnalystAssertion]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(AnalystAssertion)
            .where(AnalystAssertion.case_id == case_id)
            .order_by(AnalystAssertion.created_at.desc())
        )
    )


@router.post(
    "/{case_id}/assertions",
    response_model=AnalystAssertionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_assertion(case_id: str, payload: AnalystAssertionCreate, db: DB) -> AnalystAssertion:
    case = _require_case(db, case_id)
    _require_case_entity(db, case_id, payload.subject_entity_id)
    if bool(payload.object_entity_id) == bool(payload.object_value):
        raise HTTPException(
            status_code=422,
            detail="Provide exactly one object_entity_id or object_value",
        )
    if payload.object_entity_id:
        _require_case_entity(db, case_id, payload.object_entity_id)
    if payload.evidence_ids:
        found = set(
            db.scalars(
                select(Evidence.id).where(
                    Evidence.case_id == case_id, Evidence.id.in_(payload.evidence_ids)
                )
            )
        )
        missing = sorted(set(payload.evidence_ids) - found)
        if missing:
            raise HTTPException(
                status_code=422, detail=f"Evidence is not in this case: {', '.join(missing)}"
            )
    assertion = AnalystAssertion(
        case_id=case_id,
        **payload.model_dump(exclude={"object_value", "predicate", "rationale"}),
        object_value=payload.object_value.strip() if payload.object_value else None,
        predicate=payload.predicate.strip().lower(),
        rationale=payload.rationale.strip(),
    )
    case.updated_at = datetime.now(UTC)
    db.add(assertion)
    db.flush()
    record_audit(
        db,
        "analyst.assertion.created",
        case_id,
        {"assertion_id": assertion.id, "status": assertion.status.value},
    )
    db.commit()
    db.refresh(assertion)
    return assertion


@router.get("/{case_id}/snapshots", response_model=list[GraphSnapshotRead])
def list_snapshots(case_id: str, db: DB) -> list[GraphSnapshot]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(GraphSnapshot)
            .where(GraphSnapshot.case_id == case_id)
            .order_by(GraphSnapshot.created_at.desc())
        )
    )


@router.get("/{case_id}/snapshots/diff", response_model=SnapshotDiff)
def snapshot_diff(
    case_id: str,
    db: DB,
    older_id: str | None = None,
    newer_id: str | None = None,
) -> dict:
    snapshots = list_snapshots(case_id, db)
    if older_id and newer_id:
        older = db.get(GraphSnapshot, older_id)
        newer = db.get(GraphSnapshot, newer_id)
        if not older or not newer or older.case_id != case_id or newer.case_id != case_id:
            raise HTTPException(status_code=404, detail="Snapshot not found in this case")
    elif len(snapshots) >= 2:
        newer, older = snapshots[0], snapshots[1]
    else:
        raise HTTPException(status_code=409, detail="At least two graph snapshots are required")
    return diff_snapshots(older, newer)


@router.get("/{case_id}/integrity", response_model=IntegrityManifest)
def get_integrity_manifest(case_id: str, db: DB) -> dict:
    _require_case(db, case_id)
    return integrity_manifest(db, case_id)


@router.get("/{case_id}/export.stix.json")
def export_stix(case_id: str, db: DB) -> Response:
    _require_case(db, case_id)
    bundle = stix_bundle(db, case_id)
    record_audit(db, "case.exported", case_id, {"format": "stix-2.1"})
    db.commit()
    return Response(
        json.dumps(bundle, indent=2),
        media_type="application/stix+json",
        headers={"Content-Disposition": f'attachment; filename="openlens-{case_id[:8]}.stix.json"'},
    )
