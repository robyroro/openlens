import type {
  CaseDetail,
  CaseSummary,
  AnalystAssertion,
  AnalystNote,
  Collector,
  CollectorRun,
  EntityKind,
  Evidence,
  GraphData,
  GraphAnalytics,
  GraphSnapshot,
  GraphPath,
  IntegrityManifest,
  DetectionRule,
  Finding,
  GraphQueryRequest,
  GraphQueryResult,
  Investigation,
  SnapshotDiff,
  Monitor,
  SavedGraphQuery,
  STIXImportResult,
  SourceHealth,
  TimelineEvent,
} from "./types";

const API = import.meta.env.VITE_API_URL ?? "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = init?.body instanceof FormData
    ? init.headers
    : { "Content-Type": "application/json", ...init?.headers };
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(payload.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  listCases: () => request<CaseSummary[]>("/cases"),
  getCase: (id: string) => request<CaseDetail>(`/cases/${id}`),
  createCase: (payload: {
    title: string;
    description: string;
    tags: string[];
    seeds: { kind: EntityKind; value: string }[];
  }) => request<CaseDetail>("/cases", { method: "POST", body: JSON.stringify(payload) }),
  addSeed: (id: string, payload: { kind: EntityKind; value: string }) =>
    request(`/cases/${id}/seeds`, { method: "POST", body: JSON.stringify(payload) }),
  getGraph: (id: string) => request<GraphData>(`/cases/${id}/graph`),
  getEvidence: (id: string) => request<Evidence[]>(`/cases/${id}/evidence`),
  getTimeline: (id: string) => request<TimelineEvent[]>(`/cases/${id}/timeline`),
  getInvestigations: (id: string) =>
    request<Investigation[]>(`/cases/${id}/investigations`),
  getCollectors: () => request<Collector[]>("/collectors"),
  getCollectorRuns: (id: string) => request<CollectorRun[]>(`/cases/${id}/collector-runs`),
  getSourceHealth: (id: string) => request<SourceHealth[]>(`/cases/${id}/source-health`),
  getAnalytics: (id: string) => request<GraphAnalytics>(`/cases/${id}/analytics`),
  getPath: (id: string, sourceId: string, targetId: string) =>
    request<GraphPath>(
      `/cases/${id}/path?source_id=${encodeURIComponent(sourceId)}&target_id=${encodeURIComponent(targetId)}`,
    ),
  getSnapshots: (id: string) => request<GraphSnapshot[]>(`/cases/${id}/snapshots`),
  getSnapshotDiff: (id: string) => request<SnapshotDiff>(`/cases/${id}/snapshots/diff`),
  getIntegrity: (id: string) => request<IntegrityManifest>(`/cases/${id}/integrity`),
  getNotes: (id: string) => request<AnalystNote[]>(`/cases/${id}/notes`),
  createNote: (id: string, payload: { title: string; body: string; tags: string[] }) =>
    request<AnalystNote>(`/cases/${id}/notes`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getAssertions: (id: string) =>
    request<AnalystAssertion[]>(`/cases/${id}/assertions`),
  getRules: (id: string) => request<DetectionRule[]>(`/cases/${id}/rules`),
  installStarterRules: (id: string) =>
    request<DetectionRule[]>(`/cases/${id}/rules/starter`, { method: "POST" }),
  evaluateRules: (id: string) =>
    request<Finding[]>(`/cases/${id}/rules/evaluate`, { method: "POST" }),
  getFindings: (id: string) => request<Finding[]>(`/cases/${id}/findings`),
  setFindingStatus: (id: string, findingId: string, status: Finding["status"]) =>
    request<Finding>(`/cases/${id}/findings/${findingId}/status`, {
      method: "POST",
      body: JSON.stringify({ status }),
    }),
  getMonitors: (id: string) => request<Monitor[]>(`/cases/${id}/monitors`),
  createMonitor: (
    id: string,
    payload: { name: string; collectors: string[]; interval_minutes: number; enabled: boolean },
  ) =>
    request<Monitor>(`/cases/${id}/monitors`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runMonitor: (id: string, monitorId: string) =>
    request<{ investigation_id: string; status: string }>(
      `/cases/${id}/monitors/${monitorId}/run`,
      { method: "POST" },
    ),
  queryGraph: (id: string, query: GraphQueryRequest) =>
    request<GraphQueryResult>(`/cases/${id}/query`, {
      method: "POST",
      body: JSON.stringify(query),
    }),
  getSavedQueries: (id: string) =>
    request<SavedGraphQuery[]>(`/cases/${id}/saved-queries`),
  saveQuery: (id: string, name: string, query: GraphQueryRequest) =>
    request<SavedGraphQuery>(`/cases/${id}/saved-queries`, {
      method: "POST",
      body: JSON.stringify({ name, query }),
    }),
  importStix: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<STIXImportResult>(`/cases/${id}/import/stix`, {
      method: "POST",
      body: form,
    });
  },
  createAssertion: (
    id: string,
    payload: {
      subject_entity_id: string;
      predicate: string;
      object_entity_id?: string;
      object_value?: string;
      status: "hypothesis" | "confirmed" | "rejected";
      confidence: number;
      rationale: string;
      evidence_ids: string[];
    },
  ) =>
    request<AnalystAssertion>(`/cases/${id}/assertions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runInvestigation: (id: string, collectors: string[]) =>
    request<Investigation>(`/cases/${id}/investigations`, {
      method: "POST",
      body: JSON.stringify({ collectors }),
    }),
  exportJsonUrl: (id: string) => `${API}/cases/${id}/export.json`,
  exportCsvUrl: (id: string) => `${API}/cases/${id}/evidence.csv`,
  exportStixUrl: (id: string) => `${API}/cases/${id}/export.stix.json`,
  integrityUrl: (id: string) => `${API}/cases/${id}/integrity`,
  reportUrl: (id: string) => `${API}/cases/${id}/report.md`,
};
