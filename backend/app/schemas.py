from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .models import (
    AssertionStatus,
    CaseStatus,
    CollectorRunStatus,
    DetectionRuleType,
    DetectionSeverity,
    EntityKind,
    FindingStatus,
    InvestigationStatus,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SeedCreate(BaseModel):
    kind: EntityKind
    value: str = Field(min_length=1, max_length=2048)


class SeedRead(ORMModel):
    id: str
    kind: EntityKind
    value: str
    normalized_value: str
    created_at: datetime


class CaseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    seeds: list[SeedCreate] = Field(default_factory=list, max_length=50)


class CaseRead(ORMModel):
    id: str
    title: str
    description: str
    status: CaseStatus
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class CaseDetail(CaseRead):
    seeds: list[SeedRead]
    entity_count: int = 0
    evidence_count: int = 0
    relation_count: int = 0


class InvestigationCreate(BaseModel):
    collectors: list[str] | None = None


class InvestigationRead(ORMModel):
    id: str
    case_id: str
    status: InvestigationStatus
    collector_names: list[str]
    error_summary: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class EntityRead(ORMModel):
    id: str
    kind: EntityKind
    value: str
    normalized_value: str
    label: str
    confidence: float
    attributes: dict[str, Any]
    first_seen_at: datetime
    last_seen_at: datetime


class EvidenceRead(ORMModel):
    id: str
    investigation_id: str | None
    entity_id: str | None
    collector: str
    title: str
    source_url: str | None
    summary: str
    raw_data: dict[str, Any]
    confidence: float
    content_hash: str
    collected_at: datetime


class RelationRead(ORMModel):
    id: str
    source_entity_id: str
    target_entity_id: str
    relation_type: str
    confidence: float
    evidence_ids: list[str]
    first_seen_at: datetime


class GraphRead(BaseModel):
    entities: list[EntityRead]
    relations: list[RelationRead]


class TimelineEvent(BaseModel):
    id: str
    type: str
    title: str
    detail: str
    timestamp: datetime
    confidence: float | None = None


class CollectorInfo(BaseModel):
    name: str
    description: str
    supported_kinds: list[EntityKind]
    passive: bool
    requires_key: bool


class CollectorRunRead(ORMModel):
    id: str
    investigation_id: str
    seed_id: str
    collector: str
    status: CollectorRunStatus
    duration_ms: float
    entity_count: int
    relation_count: int
    evidence_count: int
    error: str | None
    started_at: datetime
    finished_at: datetime


class SourceHealth(BaseModel):
    collector: str
    total_runs: int
    successful_runs: int
    failed_runs: int
    success_rate: float
    average_duration_ms: float
    last_run_at: datetime
    last_error: str | None


class AnalystNoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20_000)
    tags: list[str] = Field(default_factory=list, max_length=20)


class AnalystNoteRead(ORMModel):
    id: str
    title: str
    body: str
    tags: list[str]
    author: str
    created_at: datetime
    updated_at: datetime


class AnalystAssertionCreate(BaseModel):
    subject_entity_id: str
    predicate: str = Field(min_length=1, max_length=100, pattern=r"^[a-z][a-z0-9_]*$")
    object_entity_id: str | None = None
    object_value: str | None = Field(default=None, max_length=2048)
    status: AssertionStatus = AssertionStatus.HYPOTHESIS
    confidence: float = Field(default=0.5, ge=0, le=1)
    rationale: str = Field(default="", max_length=5000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)


class AnalystAssertionRead(ORMModel):
    id: str
    subject_entity_id: str
    predicate: str
    object_entity_id: str | None
    object_value: str | None
    status: AssertionStatus
    confidence: float
    rationale: str
    evidence_ids: list[str]
    author: str
    created_at: datetime


class CentralEntity(BaseModel):
    entity: EntityRead
    degree: int
    degree_centrality: float
    betweenness_centrality: float
    pagerank: float


class GraphComponent(BaseModel):
    id: int
    size: int
    entity_ids: list[str]
    kind_distribution: dict[str, int]


class GraphAnalytics(BaseModel):
    entity_count: int
    relation_count: int
    density: float
    connected_component_count: int
    orphan_count: int
    kind_distribution: dict[str, int]
    relation_type_distribution: dict[str, int]
    confidence_distribution: dict[str, int]
    central_entities: list[CentralEntity]
    components: list[GraphComponent]
    articulation_entity_ids: list[str]


class GraphPath(BaseModel):
    found: bool
    entity_ids: list[str]
    relation_ids: list[str]
    hops: int


class GraphSnapshotRead(ORMModel):
    id: str
    investigation_id: str
    entity_count: int
    relation_count: int
    evidence_count: int
    graph_hash: str
    created_at: datetime


class SnapshotDiff(BaseModel):
    older_snapshot_id: str
    newer_snapshot_id: str
    added_entity_ids: list[str]
    removed_entity_ids: list[str]
    added_relation_ids: list[str]
    removed_relation_ids: list[str]
    entity_delta: int
    relation_delta: int
    evidence_delta: int


class IntegrityLeaf(BaseModel):
    evidence_id: str
    content_hash: str
    leaf_hash: str


class IntegrityManifest(BaseModel):
    format: str
    algorithm: str
    case_id: str
    generated_at: datetime
    evidence_count: int
    root_hash: str
    leaves: list[IntegrityLeaf]


class DetectionRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    rule_type: DetectionRuleType
    config: dict[str, Any] = Field(default_factory=dict)
    severity: DetectionSeverity = DetectionSeverity.MEDIUM
    enabled: bool = True


class DetectionRuleRead(ORMModel):
    id: str
    name: str
    description: str
    rule_type: DetectionRuleType
    config: dict[str, Any]
    severity: DetectionSeverity
    enabled: bool
    created_at: datetime


class FindingRead(ORMModel):
    id: str
    investigation_id: str | None
    rule_id: str
    title: str
    description: str
    severity: DetectionSeverity
    status: FindingStatus
    entity_ids: list[str]
    evidence_ids: list[str]
    context: dict[str, Any]
    occurrence_count: int
    first_seen_at: datetime
    last_seen_at: datetime


class FindingStatusUpdate(BaseModel):
    status: FindingStatus


class MonitorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    collectors: list[str] = Field(min_length=1, max_length=20)
    interval_minutes: int = Field(ge=15, le=525_600)
    enabled: bool = True


class MonitorRead(ORMModel):
    id: str
    name: str
    collector_names: list[str]
    interval_minutes: int
    enabled: bool
    last_run_at: datetime | None
    next_run_at: datetime
    created_at: datetime


class GraphQueryRequest(BaseModel):
    kinds: list[EntityKind] = Field(default_factory=list, max_length=20)
    relation_types: list[str] = Field(default_factory=list, max_length=50)
    min_confidence: float = Field(default=0, ge=0, le=1)
    text: str | None = Field(default=None, max_length=200)
    anchor_entity_id: str | None = None
    max_hops: int = Field(default=2, ge=0, le=5)
    limit: int = Field(default=250, ge=1, le=1_000)


class GraphQueryResult(GraphRead):
    matched_entity_count: int
    truncated: bool


class SavedGraphQueryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    query: GraphQueryRequest


class SavedGraphQueryRead(ORMModel):
    id: str
    name: str
    query: dict[str, Any]
    created_at: datetime


class STIXImportResult(BaseModel):
    entities_created: int
    entities_matched: int
    relations_created: int
    unsupported_objects: int
    warnings: list[str]
