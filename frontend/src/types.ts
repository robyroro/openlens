export type EntityKind =
  | "domain"
  | "ip"
  | "email"
  | "url"
  | "username"
  | "organization"
  | "person"
  | "certificate"
  | "nameserver"
  | "location"
  | "technology"
  | "other";

export interface Seed {
  id: string;
  kind: EntityKind;
  value: string;
  normalized_value: string;
  created_at: string;
}

export interface CaseSummary {
  id: string;
  title: string;
  description: string;
  status: "open" | "archived";
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface CaseDetail extends CaseSummary {
  seeds: Seed[];
  entity_count: number;
  evidence_count: number;
  relation_count: number;
}

export interface Entity {
  id: string;
  kind: EntityKind;
  value: string;
  normalized_value: string;
  label: string;
  confidence: number;
  attributes: Record<string, unknown>;
  first_seen_at: string;
  last_seen_at: string;
}

export interface Relation {
  id: string;
  source_entity_id: string;
  target_entity_id: string;
  relation_type: string;
  confidence: number;
  evidence_ids: string[];
  first_seen_at: string;
}

export interface GraphData {
  entities: Entity[];
  relations: Relation[];
}

export interface Evidence {
  id: string;
  investigation_id: string | null;
  entity_id: string | null;
  collector: string;
  title: string;
  source_url: string | null;
  summary: string;
  raw_data: Record<string, unknown>;
  confidence: number;
  content_hash: string;
  collected_at: string;
}

export interface TimelineEvent {
  id: string;
  type: "evidence" | "audit";
  title: string;
  detail: string;
  timestamp: string;
  confidence: number | null;
}

export interface Investigation {
  id: string;
  case_id: string;
  status: "queued" | "running" | "complete" | "partial" | "failed";
  collector_names: string[];
  error_summary: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface Collector {
  name: string;
  description: string;
  supported_kinds: EntityKind[];
  passive: boolean;
  requires_key: boolean;
}

export interface CollectorRun {
  id: string;
  investigation_id: string;
  seed_id: string;
  collector: string;
  status: "success" | "error";
  duration_ms: number;
  entity_count: number;
  relation_count: number;
  evidence_count: number;
  error: string | null;
  started_at: string;
  finished_at: string;
}

export interface SourceHealth {
  collector: string;
  total_runs: number;
  successful_runs: number;
  failed_runs: number;
  success_rate: number;
  average_duration_ms: number;
  last_run_at: string;
  last_error: string | null;
}

export interface AnalystNote {
  id: string;
  title: string;
  body: string;
  tags: string[];
  author: string;
  created_at: string;
  updated_at: string;
}

export interface AnalystAssertion {
  id: string;
  subject_entity_id: string;
  predicate: string;
  object_entity_id: string | null;
  object_value: string | null;
  status: "hypothesis" | "confirmed" | "rejected";
  confidence: number;
  rationale: string;
  evidence_ids: string[];
  author: string;
  created_at: string;
}

export interface CentralEntity {
  entity: Entity;
  degree: number;
  degree_centrality: number;
  betweenness_centrality: number;
  pagerank: number;
}

export interface GraphComponent {
  id: number;
  size: number;
  entity_ids: string[];
  kind_distribution: Record<string, number>;
}

export interface GraphAnalytics {
  entity_count: number;
  relation_count: number;
  density: number;
  connected_component_count: number;
  orphan_count: number;
  kind_distribution: Record<string, number>;
  relation_type_distribution: Record<string, number>;
  confidence_distribution: Record<"high" | "medium" | "low", number>;
  central_entities: CentralEntity[];
  components: GraphComponent[];
  articulation_entity_ids: string[];
}

export interface GraphPath {
  found: boolean;
  entity_ids: string[];
  relation_ids: string[];
  hops: number;
}

export interface GraphSnapshot {
  id: string;
  investigation_id: string;
  entity_count: number;
  relation_count: number;
  evidence_count: number;
  graph_hash: string;
  created_at: string;
}

export interface SnapshotDiff {
  older_snapshot_id: string;
  newer_snapshot_id: string;
  added_entity_ids: string[];
  removed_entity_ids: string[];
  added_relation_ids: string[];
  removed_relation_ids: string[];
  entity_delta: number;
  relation_delta: number;
  evidence_delta: number;
}

export interface IntegrityManifest {
  format: string;
  algorithm: string;
  case_id: string;
  generated_at: string;
  evidence_count: number;
  root_hash: string;
  leaves: { evidence_id: string; content_hash: string; leaf_hash: string }[];
}

export type DetectionSeverity = "info" | "low" | "medium" | "high" | "critical";

export interface DetectionRule {
  id: string;
  name: string;
  description: string;
  rule_type: "high_degree" | "low_confidence" | "collector_errors" | "new_entities" | "shared_neighbor";
  config: Record<string, unknown>;
  severity: DetectionSeverity;
  enabled: boolean;
  created_at: string;
}

export interface Finding {
  id: string;
  investigation_id: string | null;
  rule_id: string;
  title: string;
  description: string;
  severity: DetectionSeverity;
  status: "open" | "acknowledged" | "dismissed";
  entity_ids: string[];
  evidence_ids: string[];
  context: Record<string, unknown>;
  occurrence_count: number;
  first_seen_at: string;
  last_seen_at: string;
}

export interface Monitor {
  id: string;
  name: string;
  collector_names: string[];
  interval_minutes: number;
  enabled: boolean;
  last_run_at: string | null;
  next_run_at: string;
  created_at: string;
}

export interface GraphQueryRequest {
  kinds: EntityKind[];
  relation_types: string[];
  min_confidence: number;
  text: string | null;
  anchor_entity_id: string | null;
  max_hops: number;
  limit: number;
}

export interface GraphQueryResult extends GraphData {
  matched_entity_count: number;
  truncated: boolean;
}

export interface SavedGraphQuery {
  id: string;
  name: string;
  query: GraphQueryRequest;
  created_at: string;
}

export interface STIXImportResult {
  entities_created: number;
  entities_matched: number;
  relations_created: number;
  unsupported_objects: number;
  warnings: string[];
}
