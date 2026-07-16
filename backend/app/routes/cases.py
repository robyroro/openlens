import csv
import io
import json
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..collectors import collector_registry
from ..database import get_db
from ..models import AuditEvent, Case, Entity, Evidence, Investigation, Relation, Seed
from ..normalization import normalize_value
from ..schemas import (
    CaseCreate,
    CaseDetail,
    CaseRead,
    EntityRead,
    EvidenceRead,
    GraphRead,
    InvestigationCreate,
    InvestigationRead,
    RelationRead,
    SeedCreate,
    SeedRead,
    TimelineEvent,
)
from ..services.audit import record_audit
from ..services.pipeline import run_investigation
from ..services.rules import ensure_starter_rules

router = APIRouter(prefix="/cases", tags=["cases"])
DB = Annotated[Session, Depends(get_db)]


def _require_case(db: Session, case_id: str) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


def _case_detail(db: Session, case: Case) -> CaseDetail:
    entity_count = db.scalar(select(func.count()).where(Entity.case_id == case.id)) or 0
    evidence_count = db.scalar(select(func.count()).where(Evidence.case_id == case.id)) or 0
    relation_count = db.scalar(select(func.count()).where(Relation.case_id == case.id)) or 0
    return CaseDetail(
        **CaseRead.model_validate(case).model_dump(),
        seeds=[SeedRead.model_validate(seed) for seed in case.seeds],
        entity_count=entity_count,
        evidence_count=evidence_count,
        relation_count=relation_count,
    )


@router.get("", response_model=list[CaseRead])
def list_cases(db: DB) -> list[Case]:
    return list(db.scalars(select(Case).order_by(Case.updated_at.desc())))


@router.post("", response_model=CaseDetail, status_code=status.HTTP_201_CREATED)
def create_case(payload: CaseCreate, db: DB) -> CaseDetail:
    case = Case(
        title=payload.title.strip(),
        description=payload.description.strip(),
        tags=sorted({tag.strip().lower() for tag in payload.tags if tag.strip()}),
    )
    db.add(case)
    db.flush()
    for seed_payload in payload.seeds:
        try:
            normalized = normalize_value(seed_payload.kind, seed_payload.value)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        db.add(
            Seed(
                case_id=case.id,
                kind=seed_payload.kind,
                value=seed_payload.value.strip(),
                normalized_value=normalized,
            )
        )
    record_audit(
        db, "case.created", case.id, {"title": case.title, "seed_count": len(payload.seeds)}
    )
    ensure_starter_rules(db, case.id)
    db.commit()
    db.refresh(case)
    return _case_detail(db, case)


@router.get("/{case_id}", response_model=CaseDetail)
def get_case(case_id: str, db: DB) -> CaseDetail:
    return _case_detail(db, _require_case(db, case_id))


@router.post("/{case_id}/seeds", response_model=SeedRead, status_code=status.HTTP_201_CREATED)
def add_seed(case_id: str, payload: SeedCreate, db: DB) -> Seed:
    case = _require_case(db, case_id)
    try:
        normalized = normalize_value(payload.kind, payload.value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    existing = db.scalar(
        select(Seed).where(
            Seed.case_id == case_id, Seed.kind == payload.kind, Seed.normalized_value == normalized
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="Seed already exists in this case")
    seed = Seed(
        case_id=case_id,
        kind=payload.kind,
        value=payload.value.strip(),
        normalized_value=normalized,
    )
    case.updated_at = datetime.now(UTC)
    db.add(seed)
    record_audit(db, "seed.added", case_id, {"kind": payload.kind.value, "value": normalized})
    db.commit()
    db.refresh(seed)
    return seed


@router.get("/{case_id}/investigations", response_model=list[InvestigationRead])
def list_investigations(case_id: str, db: DB) -> list[Investigation]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(Investigation)
            .where(Investigation.case_id == case_id)
            .order_by(Investigation.created_at.desc())
        )
    )


@router.post(
    "/{case_id}/investigations",
    response_model=InvestigationRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_investigation(
    case_id: str,
    payload: InvestigationCreate,
    background_tasks: BackgroundTasks,
    db: DB,
) -> Investigation:
    case = _require_case(db, case_id)
    if not case.seeds:
        raise HTTPException(status_code=409, detail="Add at least one seed before collecting")
    names = payload.collectors or ["dns", "rdap", "certificates"]
    names = list(dict.fromkeys(names))
    unknown = sorted(set(names) - collector_registry.keys())
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown collectors: {', '.join(unknown)}")
    if not names:
        raise HTTPException(status_code=422, detail="Select at least one collector")
    investigation = Investigation(case_id=case_id, collector_names=names)
    db.add(investigation)
    record_audit(db, "investigation.queued", case_id, {"collectors": names})
    db.commit()
    db.refresh(investigation)
    background_tasks.add_task(run_investigation, investigation.id)
    return investigation


@router.get("/{case_id}/graph", response_model=GraphRead)
def get_graph(case_id: str, db: DB) -> GraphRead:
    _require_case(db, case_id)
    entities = list(
        db.scalars(
            select(Entity).where(Entity.case_id == case_id).order_by(Entity.kind, Entity.label)
        )
    )
    relations = list(
        db.scalars(
            select(Relation).where(Relation.case_id == case_id).order_by(Relation.first_seen_at)
        )
    )
    return GraphRead(
        entities=[EntityRead.model_validate(item) for item in entities],
        relations=[RelationRead.model_validate(item) for item in relations],
    )


@router.get("/{case_id}/evidence", response_model=list[EvidenceRead])
def list_evidence(
    case_id: str,
    db: DB,
    collector: str | None = None,
    query: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> list[Evidence]:
    _require_case(db, case_id)
    statement = select(Evidence).where(Evidence.case_id == case_id)
    if collector:
        statement = statement.where(Evidence.collector == collector)
    if query:
        pattern = f"%{query}%"
        statement = statement.where(
            or_(Evidence.title.ilike(pattern), Evidence.summary.ilike(pattern))
        )
    return list(db.scalars(statement.order_by(Evidence.collected_at.desc()).limit(limit)))


@router.get("/{case_id}/timeline", response_model=list[TimelineEvent])
def get_timeline(case_id: str, db: DB) -> list[TimelineEvent]:
    _require_case(db, case_id)
    events: list[TimelineEvent] = []
    for item in db.scalars(select(Evidence).where(Evidence.case_id == case_id)):
        events.append(
            TimelineEvent(
                id=item.id,
                type="evidence",
                title=item.title,
                detail=f"{item.collector}: {item.summary}",
                timestamp=item.collected_at,
                confidence=item.confidence,
            )
        )
    for item in db.scalars(select(AuditEvent).where(AuditEvent.case_id == case_id)):
        events.append(
            TimelineEvent(
                id=item.id,
                type="audit",
                title=item.action.replace(".", " ").title(),
                detail=json.dumps(item.details, sort_keys=True),
                timestamp=item.created_at,
            )
        )
    return sorted(events, key=lambda event: event.timestamp, reverse=True)


@router.get("/{case_id}/export.json")
def export_json(case_id: str, db: DB) -> Response:
    case = _require_case(db, case_id)
    graph = get_graph(case_id, db)
    evidence = list_evidence(case_id, limit=1000, db=db)
    payload = {
        "format": "openlens.case.v1",
        "exported_at": datetime.now(UTC).isoformat(),
        "case": _case_detail(db, case).model_dump(mode="json"),
        "graph": graph.model_dump(mode="json"),
        "evidence": [
            EvidenceRead.model_validate(item).model_dump(mode="json") for item in evidence
        ],
    }
    record_audit(db, "case.exported", case_id, {"format": "json"})
    db.commit()
    filename = f"openlens-{case_id[:8]}.json"
    return Response(
        json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{case_id}/evidence.csv")
def export_evidence_csv(case_id: str, db: DB) -> StreamingResponse:
    _require_case(db, case_id)
    evidence = list_evidence(case_id, limit=1000, db=db)
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(
        [
            "id",
            "collector",
            "title",
            "summary",
            "source_url",
            "confidence",
            "sha256",
            "collected_at",
        ]
    )
    for item in evidence:
        writer.writerow(
            [
                item.id,
                item.collector,
                item.title,
                item.summary,
                item.source_url or "",
                item.confidence,
                item.content_hash,
                item.collected_at.isoformat(),
            ]
        )
    record_audit(db, "case.exported", case_id, {"format": "csv"})
    db.commit()
    return StreamingResponse(
        iter([stream.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="openlens-{case_id[:8]}-evidence.csv"'
        },
    )
