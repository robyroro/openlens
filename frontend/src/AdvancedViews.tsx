import {
  Activity,
  ArrowRight,
  Binary,
  BookOpenText,
  CheckCircle2,
  CircleAlert,
  Clock3,
  FileCheck2,
  Fingerprint,
  GitCompareArrows,
  GitMerge,
  Lightbulb,
  Link2,
  LoaderCircle,
  Network,
  NotebookPen,
  Plus,
  Route,
  ServerCog,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { FormEvent, useMemo, useState } from "react";

import { api } from "./api";
import { entityColors } from "./graph";
import type {
  AnalystAssertion,
  AnalystNote,
  CollectorRun,
  Entity,
  Evidence,
  GraphAnalytics,
  GraphPath,
  GraphSnapshot,
  IntegrityManifest,
  SnapshotDiff,
  SourceHealth,
} from "./types";

const shortDate = (value: string) =>
  new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));

function Metric({ label, value, detail }: { label: string; value: string | number; detail: string }) {
  return (
    <div className="intel-metric">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </div>
  );
}

function PathFinder({ caseId, entities }: { caseId: string; entities: Entity[] }) {
  const [source, setSource] = useState(entities[0]?.id ?? "");
  const [target, setTarget] = useState(entities[1]?.id ?? entities[0]?.id ?? "");
  const [result, setResult] = useState<GraphPath | null>(null);
  const [loading, setLoading] = useState(false);
  const labels = useMemo(() => new Map(entities.map((item) => [item.id, item.label])), [entities]);

  async function findPath() {
    setLoading(true);
    try {
      setResult(await api.getPath(caseId, source, target));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="intel-card path-card">
      <div className="intel-card-title"><Route size={15} /><span>Relationship pathfinder</span></div>
      <p>Find the shortest evidence-backed chain between any two entities.</p>
      <div className="path-controls">
        <select value={source} onChange={(event) => setSource(event.target.value)}>
          {entities.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select>
        <ArrowRight size={15} />
        <select value={target} onChange={(event) => setTarget(event.target.value)}>
          {entities.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select>
        <button className="secondary-button" onClick={findPath} disabled={!source || !target || loading}>
          {loading ? <LoaderCircle size={14} className="spin" /> : <Route size={14} />}Trace
        </button>
      </div>
      {result && (
        result.found ? <div className="path-result"><span>{result.hops} hop{result.hops === 1 ? "" : "s"}</span>{result.entity_ids.map((id, index) => <div key={id}><i style={{ background: entityColors[entities.find((item) => item.id === id)?.kind ?? "other"] }} />{labels.get(id)}{index < result.entity_ids.length - 1 && <ArrowRight size={12} />}</div>)}</div>
          : <div className="no-path"><CircleAlert size={14} />No relationship chain connects these entities.</div>
      )}
    </section>
  );
}

export function IntelligenceView({
  caseId,
  analytics,
  snapshots,
  diff,
  integrity,
  entities,
}: {
  caseId: string;
  analytics: GraphAnalytics | null;
  snapshots: GraphSnapshot[];
  diff: SnapshotDiff | null;
  integrity: IntegrityManifest | null;
  entities: Entity[];
}) {
  if (!analytics || !analytics.entity_count) {
    return <div className="empty-panel"><div><Activity size={28} /></div><h3>Not enough graph data</h3><p>Collect at least one supported seed to calculate centrality, topology, and change intelligence.</p></div>;
  }
  const maxKind = Math.max(...Object.values(analytics.kind_distribution), 1);
  return (
    <div className="intelligence-view">
      <div className="intel-metrics">
        <Metric label="GRAPH DENSITY" value={`${(analytics.density * 100).toFixed(1)}%`} detail="Observed vs possible links" />
        <Metric label="COMPONENTS" value={analytics.connected_component_count} detail={`${analytics.orphan_count} isolated entities`} />
        <Metric label="BRIDGE NODES" value={analytics.articulation_entity_ids.length} detail="Removal fragments the graph" />
        <Metric label="INTEGRITY ROOT" value={integrity?.root_hash.slice(0, 10) ?? "pending"} detail={`${integrity?.evidence_count ?? 0} Merkle leaves`} />
      </div>
      <div className="intel-grid">
        <section className="intel-card centrality-card">
          <div className="intel-card-title"><GitMerge size={15} /><span>Central entities</span><em>PageRank + degree</em></div>
          <div className="centrality-list">
            {analytics.central_entities.map((item, index) => <div className="centrality-row" key={item.entity.id}>
              <span className="rank">{String(index + 1).padStart(2, "0")}</span>
              <i style={{ background: entityColors[item.entity.kind] }} />
              <span className="centrality-label"><strong>{item.entity.label}</strong><small>{item.entity.kind} · {item.degree} links</small></span>
              <span className="rank-bar"><i style={{ width: `${Math.max(5, item.pagerank * 100 * analytics.entity_count)}%` }} /></span>
              <code>{item.pagerank.toFixed(3)}</code>
            </div>)}
          </div>
        </section>
        <section className="intel-card distribution-card">
          <div className="intel-card-title"><Binary size={15} /><span>Entity composition</span></div>
          <div className="distribution-list">
            {Object.entries(analytics.kind_distribution).map(([kind, count]) => <div key={kind}><span><i style={{ background: entityColors[kind] }} />{kind}</span><div><i style={{ width: `${count / maxKind * 100}%`, background: entityColors[kind] }} /></div><strong>{count}</strong></div>)}
          </div>
          <div className="confidence-summary">
            <span><i className="high" />High <strong>{analytics.confidence_distribution.high}</strong></span>
            <span><i className="medium" />Medium <strong>{analytics.confidence_distribution.medium}</strong></span>
            <span><i className="low" />Low <strong>{analytics.confidence_distribution.low}</strong></span>
          </div>
        </section>
        <PathFinder caseId={caseId} entities={entities} />
        <section className="intel-card change-card">
          <div className="intel-card-title"><GitCompareArrows size={15} /><span>Investigation snapshots</span><em>{snapshots.length} saved</em></div>
          {snapshots.length ? <>
            <div className="snapshot-latest"><FileCheck2 size={18} /><span><strong>{snapshots[0].graph_hash.slice(0, 16)}…</strong><small>{shortDate(snapshots[0].created_at)} · {snapshots[0].entity_count} entities · {snapshots[0].evidence_count} evidence</small></span></div>
            {diff ? <div className="delta-grid"><span className={diff.entity_delta >= 0 ? "positive" : "negative"}><strong>{diff.entity_delta >= 0 ? "+" : ""}{diff.entity_delta}</strong>entities</span><span className={diff.relation_delta >= 0 ? "positive" : "negative"}><strong>{diff.relation_delta >= 0 ? "+" : ""}{diff.relation_delta}</strong>relations</span><span className={diff.evidence_delta >= 0 ? "positive" : "negative"}><strong>{diff.evidence_delta >= 0 ? "+" : ""}{diff.evidence_delta}</strong>evidence</span></div> : <p>Run another collection to unlock graph-to-graph change detection.</p>}
          </> : <p>A graph snapshot is sealed after each collection run.</p>}
        </section>
      </div>
    </div>
  );
}

function NoteComposer({ caseId, onSaved }: { caseId: string; onSaved: () => void }) {
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [saving, setSaving] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    try {
      await api.createNote(caseId, { title, body, tags: [] });
      setTitle(""); setBody(""); onSaved();
    } finally { setSaving(false); }
  }
  return <form className="compact-composer" onSubmit={submit}><input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Finding title" required /><textarea value={body} onChange={(event) => setBody(event.target.value)} placeholder="Record an observation, caveat, or next step…" rows={3} required /><button className="primary-button" disabled={saving}>{saving ? <LoaderCircle size={14} className="spin" /> : <Plus size={14} />}Save note</button></form>;
}

function AssertionComposer({ caseId, entities, evidence, onSaved }: { caseId: string; entities: Entity[]; evidence: Evidence[]; onSaved: () => void }) {
  const [subject, setSubject] = useState(entities[0]?.id ?? "");
  const [predicate, setPredicate] = useState("associated_with");
  const [objectValue, setObjectValue] = useState("");
  const [assertionStatus, setAssertionStatus] = useState<"hypothesis" | "confirmed" | "rejected">("hypothesis");
  const [rationale, setRationale] = useState("");
  const [saving, setSaving] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setSaving(true);
    try {
      await api.createAssertion(caseId, { subject_entity_id: subject, predicate, object_value: objectValue, status: assertionStatus, confidence: assertionStatus === "confirmed" ? .9 : .55, rationale, evidence_ids: evidence[0] ? [evidence[0].id] : [] });
      setObjectValue(""); setRationale(""); onSaved();
    } finally { setSaving(false); }
  }
  return <form className="compact-composer assertion-composer" onSubmit={submit}>
    <select value={subject} onChange={(event) => setSubject(event.target.value)}>{entities.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}</select>
    <div className="composer-row"><input value={predicate} onChange={(event) => setPredicate(event.target.value.toLowerCase().replace(/[^a-z0-9_]/g, "_"))} placeholder="predicate" required /><input value={objectValue} onChange={(event) => setObjectValue(event.target.value)} placeholder="Claimed value" required /></div>
    <div className="composer-row"><select value={assertionStatus} onChange={(event) => setAssertionStatus(event.target.value as typeof assertionStatus)}><option value="hypothesis">Hypothesis</option><option value="confirmed">Confirmed</option><option value="rejected">Rejected</option></select><input value={rationale} onChange={(event) => setRationale(event.target.value)} placeholder="Reasoning / caveat" /></div>
    <button className="primary-button" disabled={saving || !entities.length}>{saving ? <LoaderCircle size={14} className="spin" /> : <Lightbulb size={14} />}Add assertion</button>
  </form>;
}

export function NotebookView({
  caseId,
  entities,
  evidence,
  notes,
  assertions,
  sourceHealth,
  collectorRuns,
  onRefresh,
}: {
  caseId: string;
  entities: Entity[];
  evidence: Evidence[];
  notes: AnalystNote[];
  assertions: AnalystAssertion[];
  sourceHealth: SourceHealth[];
  collectorRuns: CollectorRun[];
  onRefresh: () => void;
}) {
  const entityMap = useMemo(() => new Map(entities.map((item) => [item.id, item])), [entities]);
  return <div className="notebook-view">
    <div className="notebook-grid">
      <section className="notebook-column"><div className="notebook-heading"><NotebookPen size={16} /><div><strong>Analyst notes</strong><small>Human observations and caveats</small></div><span>{notes.length}</span></div><NoteComposer caseId={caseId} onSaved={onRefresh} /><div className="note-list">{notes.map((note) => <article key={note.id}><div><BookOpenText size={14} /><span><strong>{note.title}</strong><small>{note.author} · {shortDate(note.updated_at)}</small></span></div><p>{note.body}</p></article>)}{!notes.length && <p className="column-empty">No analyst notes yet.</p>}</div></section>
      <section className="notebook-column"><div className="notebook-heading"><Lightbulb size={16} /><div><strong>Structured assertions</strong><small>Separate hypotheses from verified facts</small></div><span>{assertions.length}</span></div><AssertionComposer caseId={caseId} entities={entities} evidence={evidence} onSaved={onRefresh} /><div className="assertion-list">{assertions.map((item) => <article key={item.id} className={item.status}><div className="assertion-status">{item.status === "confirmed" ? <CheckCircle2 size={13} /> : item.status === "rejected" ? <XCircle size={13} /> : <Lightbulb size={13} />}{item.status}</div><p><strong>{entityMap.get(item.subject_entity_id)?.label ?? "Unknown entity"}</strong> <code>{item.predicate.replaceAll("_", " ")}</code> <strong>{item.object_entity_id ? entityMap.get(item.object_entity_id)?.label : item.object_value}</strong></p><small>{item.rationale || "No rationale recorded"} · {Math.round(item.confidence * 100)}% confidence</small></article>)}{!assertions.length && <p className="column-empty">No structured assertions yet.</p>}</div></section>
    </div>
    <section className="source-observability"><div className="notebook-heading"><ServerCog size={16} /><div><strong>Source observability</strong><small>Collector reliability and latency</small></div><span>{collectorRuns.length} runs</span></div>
      <div className="health-grid">{sourceHealth.map((item) => <article key={item.collector}><div><span className={`health-dot ${item.success_rate === 1 ? "healthy" : "degraded"}`} /><strong>{item.collector}</strong><em>{Math.round(item.success_rate * 100)}%</em></div><div className="health-track"><i style={{ width: `${item.success_rate * 100}%` }} /></div><small>{item.total_runs} runs · {Math.round(item.average_duration_ms)} ms avg{item.failed_runs ? ` · ${item.failed_runs} failed` : ""}</small></article>)}{!sourceHealth.length && <p className="column-empty">Run collectors to populate source telemetry.</p>}</div>
      {collectorRuns.length > 0 && <div className="run-ledger">{collectorRuns.slice(0, 8).map((run) => <div key={run.id}><span className={`run-state ${run.status}`}>{run.status === "success" ? <ShieldCheck size={12} /> : <CircleAlert size={12} />}{run.status}</span><strong>{run.collector}</strong><span>{run.entity_count}E · {run.relation_count}R · {run.evidence_count}V</span><span><Clock3 size={11} />{Math.round(run.duration_ms)} ms</span><time>{shortDate(run.finished_at)}</time></div>)}</div>}
    </section>
  </div>;
}
