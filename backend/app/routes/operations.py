import json
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..collectors import collector_registry
from ..database import get_db
from ..models import (
    Case,
    DetectionRule,
    Entity,
    Finding,
    Investigation,
    Monitor,
    SavedGraphQuery,
)
from ..schemas import (
    DetectionRuleCreate,
    DetectionRuleRead,
    FindingRead,
    FindingStatusUpdate,
    GraphQueryRequest,
    GraphQueryResult,
    MonitorCreate,
    MonitorRead,
    SavedGraphQueryCreate,
    SavedGraphQueryRead,
    STIXImportResult,
)
from ..services.audit import record_audit
from ..services.graph_query import execute_graph_query
from ..services.pipeline import run_investigation
from ..services.reports import generate_markdown_report
from ..services.rules import ensure_starter_rules, evaluate_rules, validate_rule_config
from ..services.stix_import import import_stix_bundle

router = APIRouter(prefix="/cases", tags=["operations"])
DB = Annotated[Session, Depends(get_db)]


def _require_case(db: Session, case_id: str) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case


@router.get("/{case_id}/rules", response_model=list[DetectionRuleRead])
def list_rules(case_id: str, db: DB) -> list[DetectionRule]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(DetectionRule)
            .where(DetectionRule.case_id == case_id)
            .order_by(DetectionRule.created_at)
        )
    )


@router.post(
    "/{case_id}/rules",
    response_model=DetectionRuleRead,
    status_code=status.HTTP_201_CREATED,
)
def create_rule(case_id: str, payload: DetectionRuleCreate, db: DB) -> DetectionRule:
    _require_case(db, case_id)
    try:
        config = validate_rule_config(payload.rule_type, payload.config)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid rule configuration: {exc}") from exc
    rule = DetectionRule(
        case_id=case_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        rule_type=payload.rule_type,
        config=config,
        severity=payload.severity,
        enabled=payload.enabled,
    )
    db.add(rule)
    db.flush()
    record_audit(db, "detection.rule.created", case_id, {"rule_id": rule.id})
    db.commit()
    db.refresh(rule)
    return rule


@router.post("/{case_id}/rules/starter", response_model=list[DetectionRuleRead])
def install_starter_rules(case_id: str, db: DB) -> list[DetectionRule]:
    _require_case(db, case_id)
    ensure_starter_rules(db, case_id)
    record_audit(db, "detection.starter_rules.installed", case_id)
    db.commit()
    return list_rules(case_id, db)


@router.post("/{case_id}/rules/evaluate", response_model=list[FindingRead])
def evaluate_case_rules(case_id: str, db: DB) -> list[Finding]:
    _require_case(db, case_id)
    findings = evaluate_rules(db, case_id)
    record_audit(db, "detection.rules.evaluated", case_id, {"finding_count": len(findings)})
    db.commit()
    return findings


@router.get("/{case_id}/findings", response_model=list[FindingRead])
def list_findings(case_id: str, db: DB) -> list[Finding]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(Finding).where(Finding.case_id == case_id).order_by(Finding.last_seen_at.desc())
        )
    )


@router.post("/{case_id}/findings/{finding_id}/status", response_model=FindingRead)
def update_finding_status(
    case_id: str, finding_id: str, payload: FindingStatusUpdate, db: DB
) -> Finding:
    _require_case(db, case_id)
    finding = db.get(Finding, finding_id)
    if not finding or finding.case_id != case_id:
        raise HTTPException(status_code=404, detail="Finding not found")
    finding.status = payload.status
    record_audit(
        db,
        "detection.finding.status_changed",
        case_id,
        {"finding_id": finding.id, "status": finding.status.value},
    )
    db.commit()
    db.refresh(finding)
    return finding


@router.get("/{case_id}/monitors", response_model=list[MonitorRead])
def list_monitors(case_id: str, db: DB) -> list[Monitor]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(Monitor).where(Monitor.case_id == case_id).order_by(Monitor.created_at.desc())
        )
    )


@router.post("/{case_id}/monitors", response_model=MonitorRead, status_code=status.HTTP_201_CREATED)
def create_monitor(case_id: str, payload: MonitorCreate, db: DB) -> Monitor:
    case = _require_case(db, case_id)
    if not case.seeds:
        raise HTTPException(status_code=409, detail="A monitor requires at least one case seed")
    collectors = list(dict.fromkeys(payload.collectors))
    unknown = sorted(set(collectors) - collector_registry.keys())
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown collectors: {', '.join(unknown)}")
    now = datetime.now(UTC)
    monitor = Monitor(
        case_id=case_id,
        name=payload.name.strip(),
        collector_names=collectors,
        interval_minutes=payload.interval_minutes,
        enabled=payload.enabled,
        next_run_at=now + timedelta(minutes=payload.interval_minutes),
    )
    db.add(monitor)
    db.flush()
    record_audit(db, "monitor.created", case_id, {"monitor_id": monitor.id})
    db.commit()
    db.refresh(monitor)
    return monitor


@router.post("/{case_id}/monitors/{monitor_id}/run", status_code=status.HTTP_202_ACCEPTED)
def run_monitor_now(
    case_id: str,
    monitor_id: str,
    background_tasks: BackgroundTasks,
    db: DB,
) -> dict[str, str]:
    _require_case(db, case_id)
    monitor = db.get(Monitor, monitor_id)
    if not monitor or monitor.case_id != case_id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    investigation = Investigation(case_id=case_id, collector_names=monitor.collector_names)
    now = datetime.now(UTC)
    monitor.last_run_at = now
    monitor.next_run_at = now + timedelta(minutes=monitor.interval_minutes)
    db.add(investigation)
    db.flush()
    record_audit(
        db,
        "monitor.triggered",
        case_id,
        {"monitor_id": monitor.id, "investigation_id": investigation.id, "manual": True},
    )
    db.commit()
    background_tasks.add_task(run_investigation, investigation.id)
    return {"investigation_id": investigation.id, "status": "queued"}


@router.post("/{case_id}/query", response_model=GraphQueryResult)
def query_graph(case_id: str, payload: GraphQueryRequest, db: DB) -> dict:
    _require_case(db, case_id)
    if payload.anchor_entity_id:
        anchor = db.get(Entity, payload.anchor_entity_id)
        if not anchor or anchor.case_id != case_id:
            raise HTTPException(status_code=422, detail="Anchor entity is not in this case")
    return execute_graph_query(db, case_id, payload)


@router.get("/{case_id}/saved-queries", response_model=list[SavedGraphQueryRead])
def list_saved_queries(case_id: str, db: DB) -> list[SavedGraphQuery]:
    _require_case(db, case_id)
    return list(
        db.scalars(
            select(SavedGraphQuery)
            .where(SavedGraphQuery.case_id == case_id)
            .order_by(SavedGraphQuery.created_at.desc())
        )
    )


@router.post(
    "/{case_id}/saved-queries",
    response_model=SavedGraphQueryRead,
    status_code=status.HTTP_201_CREATED,
)
def save_graph_query(case_id: str, payload: SavedGraphQueryCreate, db: DB) -> SavedGraphQuery:
    _require_case(db, case_id)
    saved = SavedGraphQuery(
        case_id=case_id,
        name=payload.name.strip(),
        query=payload.query.model_dump(mode="json"),
    )
    db.add(saved)
    db.flush()
    record_audit(db, "graph.query.saved", case_id, {"query_id": saved.id})
    db.commit()
    db.refresh(saved)
    return saved


@router.post("/{case_id}/saved-queries/{query_id}/execute", response_model=GraphQueryResult)
def execute_saved_query(case_id: str, query_id: str, db: DB) -> dict:
    _require_case(db, case_id)
    saved = db.get(SavedGraphQuery, query_id)
    if not saved or saved.case_id != case_id:
        raise HTTPException(status_code=404, detail="Saved query not found")
    return execute_graph_query(db, case_id, GraphQueryRequest.model_validate(saved.query))


@router.post("/{case_id}/import/stix", response_model=STIXImportResult)
async def import_stix(
    case_id: str,
    db: DB,
    file: Annotated[UploadFile, File(description="STIX 2.1 JSON bundle")],
) -> dict:
    _require_case(db, case_id)
    raw = await file.read(5_000_001)
    if len(raw) > 5_000_000:
        raise HTTPException(status_code=413, detail="STIX bundle exceeds the 5 MB limit")
    try:
        payload = json.loads(raw)
        result = import_stix_bundle(db, case_id, payload, file.filename or "bundle.json")
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=f"Invalid STIX bundle: {exc}") from exc
    record_audit(db, "case.stix_imported", case_id, result)
    db.commit()
    return result


@router.get("/{case_id}/report.md")
def export_markdown_report(case_id: str, db: DB) -> Response:
    case = _require_case(db, case_id)
    report = generate_markdown_report(db, case_id)
    record_audit(db, "case.exported", case_id, {"format": "markdown-report"})
    db.commit()
    safe_title = re.sub(r"[^a-z0-9]+", "-", case.title.lower()).strip("-")[:50] or "case"
    filename = f"openlens-{safe_title}.md"
    return Response(
        report,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
