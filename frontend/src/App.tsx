import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  type Node,
} from "@xyflow/react";
import {
  Activity,
  Archive,
  ArrowRight,
  BookOpen,
  Box,
  Braces,
  Check,
  ChevronDown,
  CircleAlert,
  Clock3,
  Database,
  Download,
  ExternalLink,
  FileJson,
  Fingerprint,
  GitBranch,
  Globe2,
  Hash,
  KeyRound,
  LayoutDashboard,
  Link2,
  ListFilter,
  LoaderCircle,
  Menu,
  Network,
  BrainCircuit,
  NotebookPen,
  Plus,
  Radar,
  RefreshCcw,
  Search,
  ShieldCheck,
  Sparkles,
  Table2,
  Workflow,
  X,
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";

import { api } from "./api";
import { IntelligenceView, NotebookView } from "./AdvancedViews";
import { entityColors, graphElements } from "./graph";
import { OperationsView } from "./OperationsView";
import type {
  AnalystAssertion,
  AnalystNote,
  CaseDetail,
  CaseSummary,
  Collector,
  CollectorRun,
  DetectionRule,
  Entity,
  EntityKind,
  Evidence,
  GraphAnalytics,
  GraphData,
  GraphSnapshot,
  IntegrityManifest,
  Investigation,
  Finding,
  Monitor,
  SavedGraphQuery,
  SnapshotDiff,
  SourceHealth,
  TimelineEvent,
} from "./types";

type Tab = "graph" | "intelligence" | "operations" | "evidence" | "timeline" | "notebook";

const seedKinds: { value: EntityKind; label: string }[] = [
  { value: "domain", label: "Domain" },
  { value: "ip", label: "IP address" },
  { value: "email", label: "Email" },
  { value: "url", label: "URL" },
  { value: "username", label: "Username" },
];

const date = (value: string) =>
  new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(
    new Date(value),
  );

const dateTime = (value: string) =>
  new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));

function Logo() {
  return (
    <div className="brand-mark" aria-hidden="true">
      <span />
      <Radar size={21} />
    </div>
  );
}

function Sidebar({
  cases,
  activeId,
  onSelect,
  onNew,
  open,
  onClose,
}: {
  cases: CaseSummary[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  open: boolean;
  onClose: () => void;
}) {
  return (
    <aside className={`sidebar ${open ? "sidebar-open" : ""}`}>
      <div className="brand-row">
        <Logo />
        <div>
          <div className="brand-name">OPENLENS</div>
          <div className="brand-subtitle">investigation workbench</div>
        </div>
        <button className="icon-button mobile-only" onClick={onClose} aria-label="Close navigation">
          <X size={18} />
        </button>
      </div>

      <nav className="primary-nav" aria-label="Primary">
        <button className="nav-item active">
          <LayoutDashboard size={17} />
          Investigations
          <span className="nav-count">{cases.length}</span>
        </button>
        <a className="nav-item" href="http://localhost:8000/docs" target="_blank" rel="noreferrer">
          <BookOpen size={17} />
          API reference
          <ExternalLink size={13} className="nav-trailing" />
        </a>
      </nav>

      <div className="case-section-heading">
        <span>Recent cases</span>
        <button className="icon-button small" onClick={onNew} aria-label="New case">
          <Plus size={15} />
        </button>
      </div>
      <div className="case-list">
        {cases.map((item) => (
          <button
            key={item.id}
            className={`case-item ${item.id === activeId ? "selected" : ""}`}
            onClick={() => {
              onSelect(item.id);
              onClose();
            }}
          >
            <span className="case-indicator" />
            <span className="case-item-copy">
              <strong>{item.title}</strong>
              <small>{item.tags[0] ?? date(item.updated_at)}</small>
            </span>
            <ArrowRight size={14} />
          </button>
        ))}
      </div>

      <div className="safety-card">
        <div className="safety-icon">
          <ShieldCheck size={17} />
        </div>
        <div>
          <strong>Passive mode</strong>
          <p>Public sources only. Every observation preserves provenance.</p>
        </div>
      </div>
      <div className="sidebar-footer">
        <span className="status-dot" /> API connected
        <span>v0.3.0</span>
      </div>
    </aside>
  );
}

function NewCase({
  onCreated,
  onCancel,
}: {
  onCreated: (item: CaseDetail) => void;
  onCancel?: () => void;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [kind, setKind] = useState<EntityKind>("domain");
  const [value, setValue] = useState("");
  const [tags, setTags] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const item = await api.createCase({
        title,
        description,
        tags: tags.split(",").map((tag) => tag.trim()).filter(Boolean),
        seeds: value.trim() ? [{ kind, value: value.trim() }] : [],
      });
      onCreated(item);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create case");
    } finally {
      setSaving(false);
    }
  }

  async function createDemo() {
    setSaving(true);
    setError(null);
    try {
      const item = await api.createCase({
        title: "Northstar exposure review",
        description: "A demonstration investigation using synthetic, offline evidence.",
        tags: ["demo", "external-attack-surface"],
        seeds: [{ kind: "domain", value: "northstar.example" }],
      });
      await api.runInvestigation(item.id, ["demo"]);
      onCreated(item);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create demo");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="new-case-page">
      <section className="welcome-copy">
        <div className="eyebrow"><Sparkles size={14} /> Evidence-first intelligence</div>
        <h1>Turn scattered signals into a defensible investigation.</h1>
        <p>
          Begin with one public identifier. OpenLens keeps every source, relationship, confidence
          score, and collection event traceable from first observation to final export.
        </p>
        <div className="feature-list">
          <div><Network size={19} /><span><strong>Entity graph</strong>Connect domains, infrastructure, certificates, and organizations.</span></div>
          <div><Fingerprint size={19} /><span><strong>Verifiable evidence</strong>SHA-256 integrity hashes and original source URLs on every record.</span></div>
          <div><ShieldCheck size={19} /><span><strong>Safe by default</strong>Passive public-data collectors with explicit scope and rate limits.</span></div>
        </div>
      </section>

      <section className="new-case-card">
        <div className="card-kicker">NEW INVESTIGATION</div>
        <h2>Open a case</h2>
        <p>Give the research a clear purpose and a starting point.</p>
        <form onSubmit={submit}>
          <label>
            Case name
            <input
              autoFocus
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Acme external exposure review"
              maxLength={200}
              required
            />
          </label>
          <label>
            Research question <span className="optional">optional</span>
            <textarea
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              placeholder="What are we trying to establish?"
              rows={3}
            />
          </label>
          <div className="seed-input-row">
            <label>
              Seed type
              <select value={kind} onChange={(event) => setKind(event.target.value as EntityKind)}>
                {seedKinds.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label>
              Seed value <span className="optional">optional</span>
              <input value={value} onChange={(event) => setValue(event.target.value)} placeholder="example.com" />
            </label>
          </div>
          <label>
            Tags <span className="optional">comma separated</span>
            <input value={tags} onChange={(event) => setTags(event.target.value)} placeholder="client, infrastructure" />
          </label>
          {error && <div className="form-error"><CircleAlert size={15} />{error}</div>}
          <button className="primary-button full" disabled={saving}>
            {saving ? <LoaderCircle size={16} className="spin" /> : <Plus size={16} />}
            Create investigation
          </button>
          {onCancel && <button type="button" className="text-button full" onClick={onCancel}>Cancel</button>}
        </form>
        <div className="demo-divider"><span>or explore safely</span></div>
        <button type="button" className="demo-button" onClick={createDemo} disabled={saving}>
          <Radar size={17} /> Load offline demo <ArrowRight size={15} />
        </button>
      </section>
    </main>
  );
}

function StatCard({ icon, label, value, detail }: { icon: React.ReactNode; label: string; value: number; detail: string }) {
  return (
    <div className="stat-card">
      <div className="stat-top"><span className="stat-icon">{icon}</span><span>{label}</span></div>
      <strong>{value.toLocaleString()}</strong>
      <small>{detail}</small>
    </div>
  );
}

function AddSeedModal({ caseId, onClose, onAdded }: { caseId: string; onClose: () => void; onAdded: () => void }) {
  const [kind, setKind] = useState<EntityKind>("domain");
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await api.addSeed(caseId, { kind, value });
      onAdded();
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not add seed");
    } finally {
      setSaving(false);
    }
  }
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <div className="modal" role="dialog" aria-modal="true" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-header"><div><span className="card-kicker">EXPAND SCOPE</span><h3>Add an investigation seed</h3></div><button className="icon-button" onClick={onClose}><X size={18} /></button></div>
        <form onSubmit={submit}>
          <label>Identifier type<select value={kind} onChange={(e) => setKind(e.target.value as EntityKind)}>{seedKinds.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
          <label>Public identifier<input autoFocus value={value} onChange={(e) => setValue(e.target.value)} placeholder={kind === "ip" ? "1.1.1.1" : "example.com"} required /></label>
          <p className="fine-print"><ShieldCheck size={14} /> Adding a seed does not collect data until you explicitly run collectors.</p>
          {error && <div className="form-error"><CircleAlert size={15} />{error}</div>}
          <div className="modal-actions"><button type="button" className="secondary-button" onClick={onClose}>Cancel</button><button className="primary-button" disabled={saving}>{saving ? <LoaderCircle size={16} className="spin" /> : <Plus size={16} />}Add seed</button></div>
        </form>
      </div>
    </div>
  );
}

function RunModal({ caseId, collectors, onClose, onStarted }: { caseId: string; collectors: Collector[]; onClose: () => void; onStarted: () => void }) {
  const [selected, setSelected] = useState<string[]>(collectors.filter((item) => item.name !== "demo").map((item) => item.name));
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run() {
    setRunning(true);
    setError(null);
    try {
      await api.runInvestigation(caseId, selected);
      onStarted();
      onClose();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start investigation");
    } finally {
      setRunning(false);
    }
  }
  return (
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <div className="modal run-modal" role="dialog" aria-modal="true" onMouseDown={(e) => e.stopPropagation()}>
        <div className="modal-header"><div><span className="card-kicker">COLLECTION PLAN</span><h3>Choose passive sources</h3></div><button className="icon-button" onClick={onClose}><X size={18} /></button></div>
        <p className="modal-intro">Each adapter only queries its documented public endpoint. A source failure will not discard results from other collectors.</p>
        <div className="collector-list">
          {collectors.map((collector) => {
            const checked = selected.includes(collector.name);
            return <button key={collector.name} type="button" className={`collector-option ${checked ? "checked" : ""}`} onClick={() => setSelected(checked ? selected.filter((name) => name !== collector.name) : [...selected, collector.name])}>
              <span className="checkbox">{checked && <Check size={13} />}</span>
              <span><strong>{collector.name}</strong><small>{collector.description}</small><em>{collector.passive ? "PASSIVE" : "ACTIVE"}{collector.name === "demo" ? " · OFFLINE" : ""}</em></span>
            </button>;
          })}
        </div>
        {error && <div className="form-error"><CircleAlert size={15} />{error}</div>}
        <div className="modal-actions"><button className="secondary-button" onClick={onClose}>Cancel</button><button className="primary-button" onClick={run} disabled={!selected.length || running}>{running ? <LoaderCircle size={16} className="spin" /> : <Radar size={16} />}Run {selected.length} collector{selected.length === 1 ? "" : "s"}</button></div>
      </div>
    </div>
  );
}

function EntityDrawer({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  return (
    <aside className="entity-drawer">
      <div className="drawer-heading"><span className="entity-kind-dot" style={{ background: entityColors[entity.kind] }} /><span>{entity.kind}</span><button className="icon-button" onClick={onClose}><X size={17} /></button></div>
      <h3>{entity.label}</h3>
      <div className="confidence-row"><span>Confidence</span><div className="confidence-track"><i style={{ width: `${entity.confidence * 100}%` }} /></div><strong>{Math.round(entity.confidence * 100)}%</strong></div>
      <dl className="entity-details">
        <div><dt>Normalized value</dt><dd>{entity.normalized_value}</dd></div>
        <div><dt>First observed</dt><dd>{dateTime(entity.first_seen_at)}</dd></div>
        <div><dt>Last observed</dt><dd>{dateTime(entity.last_seen_at)}</dd></div>
      </dl>
      {Object.keys(entity.attributes).length > 0 && <><h4>Attributes</h4><pre>{JSON.stringify(entity.attributes, null, 2)}</pre></>}
    </aside>
  );
}

function GraphView({ graph }: { graph: GraphData }) {
  const { nodes, edges } = useMemo(() => graphElements(graph), [graph]);
  const [selected, setSelected] = useState<Entity | null>(null);
  if (!nodes.length) return <EmptyPanel icon={<Network size={28} />} title="No relationships mapped yet" detail="Run a collector to transform your seeds into an evidence-backed entity graph." />;
  return (
    <div className="graph-shell">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        minZoom={0.15}
        maxZoom={2}
        onNodeClick={(_, node: Node) => setSelected((node.data as { entity: Entity }).entity)}
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#274039" />
        <Controls showInteractive={false} />
        <MiniMap pannable zoomable nodeColor={(node) => entityColors[(node.data as { entity: Entity }).entity.kind] ?? entityColors.other} maskColor="rgba(3, 10, 8, .72)" />
      </ReactFlow>
      <div className="graph-legend">
        {["domain", "ip", "organization", "nameserver", "certificate"].map((kind) => <span key={kind}><i style={{ background: entityColors[kind] }} />{kind}</span>)}
      </div>
      {selected && <EntityDrawer entity={selected} onClose={() => setSelected(null)} />}
    </div>
  );
}

function EmptyPanel({ icon, title, detail }: { icon: React.ReactNode; title: string; detail: string }) {
  return <div className="empty-panel"><div>{icon}</div><h3>{title}</h3><p>{detail}</p></div>;
}

function EvidenceView({ evidence }: { evidence: Evidence[] }) {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Evidence | null>(null);
  const filtered = evidence.filter((item) => `${item.title} ${item.summary} ${item.collector}`.toLowerCase().includes(query.toLowerCase()));
  if (!evidence.length) return <EmptyPanel icon={<Database size={28} />} title="No evidence collected" detail="Collected observations appear here with their source, confidence, and integrity fingerprint." />;
  return (
    <div className="evidence-layout">
      <div className="evidence-main">
        <div className="table-toolbar"><div className="search-box"><Search size={15} /><input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Filter evidence…" /></div><span>{filtered.length} records</span></div>
        <div className="table-wrap"><table><thead><tr><th>Observation</th><th>Source</th><th>Confidence</th><th>Collected</th><th /></tr></thead><tbody>
          {filtered.map((item) => <tr key={item.id} onClick={() => setSelected(item)} className={selected?.id === item.id ? "active-row" : ""}>
            <td><strong>{item.title}</strong><small>{item.summary}</small></td>
            <td><span className="source-chip">{item.collector}</span></td>
            <td><span className={`score ${item.confidence >= .85 ? "high" : "medium"}`}>{Math.round(item.confidence * 100)}%</span></td>
            <td>{dateTime(item.collected_at)}</td><td><ArrowRight size={14} /></td>
          </tr>)}
        </tbody></table></div>
      </div>
      {selected && <aside className="evidence-detail"><div className="drawer-heading"><span>Evidence detail</span><button className="icon-button" onClick={() => setSelected(null)}><X size={17} /></button></div><h3>{selected.title}</h3><p>{selected.summary}</p>{selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer"><ExternalLink size={14} />Open original source</a>}<h4><Fingerprint size={14} /> SHA-256 integrity</h4><code>{selected.content_hash}</code><h4><Braces size={14} /> Source payload</h4><pre>{JSON.stringify(selected.raw_data, null, 2)}</pre></aside>}
    </div>
  );
}

function TimelineView({ timeline }: { timeline: TimelineEvent[] }) {
  if (!timeline.length) return <EmptyPanel icon={<Clock3 size={28} />} title="Timeline is empty" detail="Collection activity and evidence observations will be ordered here." />;
  return <div className="timeline"><div className="timeline-line" />{timeline.map((item) => <article key={item.id} className="timeline-event"><span className={`timeline-marker ${item.type}`} /> <time>{dateTime(item.timestamp)}</time><div><span className="source-chip">{item.type}</span><h3>{item.title}</h3><p>{item.detail}</p></div>{item.confidence != null && <span className="timeline-score">{Math.round(item.confidence * 100)}%</span>}</article>)}</div>;
}

function Workspace({
  detail,
  graph,
  evidence,
  timeline,
  investigations,
  collectors,
  analytics,
  snapshots,
  snapshotDiff,
  integrity,
  notes,
  assertions,
  sourceHealth,
  collectorRuns,
  rules,
  findings,
  monitors,
  savedQueries,
  loading,
  onRefresh,
}: {
  detail: CaseDetail;
  graph: GraphData;
  evidence: Evidence[];
  timeline: TimelineEvent[];
  investigations: Investigation[];
  collectors: Collector[];
  analytics: GraphAnalytics | null;
  snapshots: GraphSnapshot[];
  snapshotDiff: SnapshotDiff | null;
  integrity: IntegrityManifest | null;
  notes: AnalystNote[];
  assertions: AnalystAssertion[];
  sourceHealth: SourceHealth[];
  collectorRuns: CollectorRun[];
  rules: DetectionRule[];
  findings: Finding[];
  monitors: Monitor[];
  savedQueries: SavedGraphQuery[];
  loading: boolean;
  onRefresh: () => void;
}) {
  const [tab, setTab] = useState<Tab>("graph");
  const [showRun, setShowRun] = useState(false);
  const [showSeed, setShowSeed] = useState(false);
  const [showExport, setShowExport] = useState(false);
  const latest = investigations[0];
  const active = latest && ["queued", "running"].includes(latest.status);
  return (
    <main className="workspace">
      <header className="case-header">
        <div>
          <div className="breadcrumbs"><span>Investigations</span><span>/</span><span>CASE-{detail.id.slice(0, 6).toUpperCase()}</span></div>
          <div className="title-row"><h1>{detail.title}</h1><span className="open-badge"><i />{detail.status}</span></div>
          <p>{detail.description || "No research question has been recorded for this case."}</p>
          <div className="tag-row">{detail.tags.map((tag) => <span key={tag}>#{tag}</span>)}<span className="case-date">Opened {date(detail.created_at)}</span></div>
        </div>
        <div className="header-actions">
          <button className="secondary-button" onClick={() => setShowSeed(true)}><Plus size={16} />Add seed</button>
          <div className="export-wrap"><button className="secondary-button" onClick={() => setShowExport(!showExport)}><Download size={16} />Export<ChevronDown size={14} /></button>{showExport && <div className="export-menu"><a href={api.exportJsonUrl(detail.id)}><FileJson size={15} /><span><strong>Case bundle</strong><small>JSON with graph and evidence</small></span></a><a href={api.exportStixUrl(detail.id)}><Network size={15} /><span><strong>STIX 2.1 bundle</strong><small>Threat-intelligence interchange</small></span></a><a href={api.exportCsvUrl(detail.id)}><Table2 size={15} /><span><strong>Evidence table</strong><small>CSV for further analysis</small></span></a><a href={api.integrityUrl(detail.id)} target="_blank" rel="noreferrer"><Fingerprint size={15} /><span><strong>Integrity manifest</strong><small>SHA-256 Merkle proof</small></span></a></div>}</div>
          <button className="primary-button" onClick={() => setShowRun(true)} disabled={!!active}>{active ? <LoaderCircle size={16} className="spin" /> : <Radar size={16} />}{active ? "Collecting…" : "Run collectors"}</button>
        </div>
      </header>

      {latest?.status === "partial" && <div className="warning-banner"><CircleAlert size={16} /><span><strong>Collection completed with source errors.</strong> Available results were preserved.</span><button className="text-button" onClick={() => setShowRun(true)}>Review and retry</button></div>}

      <section className="stat-grid">
        <StatCard icon={<Box size={17} />} label="ENTITIES" value={detail.entity_count} detail={`${new Set(graph.entities.map((item) => item.kind)).size} entity types`} />
        <StatCard icon={<GitBranch size={17} />} label="RELATIONSHIPS" value={detail.relation_count} detail="Evidence-backed links" />
        <StatCard icon={<Database size={17} />} label="EVIDENCE" value={detail.evidence_count} detail={`${new Set(evidence.map((item) => item.collector)).size} public sources`} />
        <StatCard icon={<KeyRound size={17} />} label="SEEDS" value={detail.seeds.length} detail={detail.seeds.map((item) => item.kind).join(", ") || "Add a starting point"} />
      </section>

      <section className="analysis-panel">
        <div className="panel-tabs">
          <button className={tab === "graph" ? "active" : ""} onClick={() => setTab("graph")}><Network size={15} />Entity graph<span>{detail.entity_count}</span></button>
          <button className={tab === "intelligence" ? "active" : ""} onClick={() => setTab("intelligence")}><BrainCircuit size={15} />Intelligence<span>{analytics?.central_entities.length ?? 0}</span></button>
          <button className={tab === "operations" ? "active" : ""} onClick={() => setTab("operations")}><Workflow size={15} />Operations<span>{findings.filter((item) => item.status === "open").length}</span></button>
          <button className={tab === "evidence" ? "active" : ""} onClick={() => setTab("evidence")}><Table2 size={15} />Evidence<span>{detail.evidence_count}</span></button>
          <button className={tab === "timeline" ? "active" : ""} onClick={() => setTab("timeline")}><Clock3 size={15} />Timeline<span>{timeline.length}</span></button>
          <button className={tab === "notebook" ? "active" : ""} onClick={() => setTab("notebook")}><NotebookPen size={15} />Notebook<span>{notes.length + assertions.length}</span></button>
          <button className="refresh-button" onClick={onRefresh} title="Refresh data"><RefreshCcw size={14} className={loading ? "spin" : ""} /></button>
        </div>
        <div className="panel-body">
          {tab === "graph" && <GraphView graph={graph} />}
          {tab === "intelligence" && <IntelligenceView caseId={detail.id} analytics={analytics} snapshots={snapshots} diff={snapshotDiff} integrity={integrity} entities={graph.entities} />}
          {tab === "operations" && <OperationsView caseId={detail.id} entities={graph.entities} collectors={collectors} rules={rules} findings={findings} monitors={monitors} savedQueries={savedQueries} onRefresh={onRefresh} />}
          {tab === "evidence" && <EvidenceView evidence={evidence} />}
          {tab === "timeline" && <TimelineView timeline={timeline} />}
          {tab === "notebook" && <NotebookView caseId={detail.id} entities={graph.entities} evidence={evidence} notes={notes} assertions={assertions} sourceHealth={sourceHealth} collectorRuns={collectorRuns} onRefresh={onRefresh} />}
        </div>
      </section>

      {showRun && <RunModal caseId={detail.id} collectors={collectors} onClose={() => setShowRun(false)} onStarted={onRefresh} />}
      {showSeed && <AddSeedModal caseId={detail.id} onClose={() => setShowSeed(false)} onAdded={onRefresh} />}
    </main>
  );
}

export default function App() {
  const [cases, setCases] = useState<CaseSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CaseDetail | null>(null);
  const [graph, setGraph] = useState<GraphData>({ entities: [], relations: [] });
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [collectors, setCollectors] = useState<Collector[]>([]);
  const [analytics, setAnalytics] = useState<GraphAnalytics | null>(null);
  const [snapshots, setSnapshots] = useState<GraphSnapshot[]>([]);
  const [snapshotDiff, setSnapshotDiff] = useState<SnapshotDiff | null>(null);
  const [integrity, setIntegrity] = useState<IntegrityManifest | null>(null);
  const [notes, setNotes] = useState<AnalystNote[]>([]);
  const [assertions, setAssertions] = useState<AnalystAssertion[]>([]);
  const [sourceHealth, setSourceHealth] = useState<SourceHealth[]>([]);
  const [collectorRuns, setCollectorRuns] = useState<CollectorRun[]>([]);
  const [rules, setRules] = useState<DetectionRule[]>([]);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [savedQueries, setSavedQueries] = useState<SavedGraphQuery[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [newCase, setNewCase] = useState(false);
  const [mobileNav, setMobileNav] = useState(false);

  const reloadCases = useCallback(async () => {
    const items = await api.listCases();
    setCases(items);
    return items;
  }, []);

  const loadWorkspace = useCallback(async (id: string) => {
    setLoading(true);
    setError(null);
    try {
      const [caseDetail, graphData, evidenceData, timelineData, investigationData, analyticsData, snapshotData, diffData, integrityData, noteData, assertionData, healthData, runData, ruleData, findingData, monitorData, queryData] = await Promise.all([
        api.getCase(id), api.getGraph(id), api.getEvidence(id), api.getTimeline(id), api.getInvestigations(id), api.getAnalytics(id), api.getSnapshots(id), api.getSnapshotDiff(id).catch(() => null), api.getIntegrity(id), api.getNotes(id), api.getAssertions(id), api.getSourceHealth(id), api.getCollectorRuns(id), api.getRules(id), api.getFindings(id), api.getMonitors(id), api.getSavedQueries(id),
      ]);
      setDetail(caseDetail);
      setGraph(graphData);
      setEvidence(evidenceData);
      setTimeline(timelineData);
      setInvestigations(investigationData);
      setAnalytics(analyticsData);
      setSnapshots(snapshotData);
      setSnapshotDiff(diffData);
      setIntegrity(integrityData);
      setNotes(noteData);
      setAssertions(assertionData);
      setSourceHealth(healthData);
      setCollectorRuns(runData);
      setRules(ruleData);
      setFindings(findingData);
      setMonitors(monitorData);
      setSavedQueries(queryData);
      await reloadCases();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load investigation");
    } finally {
      setLoading(false);
    }
  }, [reloadCases]);

  useEffect(() => {
    Promise.all([reloadCases(), api.getCollectors()])
      .then(([items, sourceList]) => {
        setCollectors(sourceList);
        if (items[0]) setActiveId(items[0].id);
        else setNewCase(true);
      })
      .catch((reason) => setError(reason instanceof Error ? reason.message : "API unavailable"))
      .finally(() => setLoading(false));
  }, [reloadCases]);

  useEffect(() => {
    if (activeId && !newCase) loadWorkspace(activeId);
  }, [activeId, loadWorkspace, newCase]);

  const isCollecting = investigations.some((item) => ["queued", "running"].includes(item.status));
  useEffect(() => {
    if (!activeId || !isCollecting) return;
    const timer = window.setInterval(() => loadWorkspace(activeId), 1800);
    return () => window.clearInterval(timer);
  }, [activeId, isCollecting, loadWorkspace]);

  async function created(item: CaseDetail) {
    await reloadCases();
    setActiveId(item.id);
    setNewCase(false);
    await loadWorkspace(item.id);
  }

  return (
    <div className="app-shell">
      <Sidebar cases={cases} activeId={activeId} onSelect={(id) => { setActiveId(id); setNewCase(false); }} onNew={() => setNewCase(true)} open={mobileNav} onClose={() => setMobileNav(false)} />
      <button className="mobile-menu mobile-only" onClick={() => setMobileNav(true)}><Menu size={20} /></button>
      {error && <div className="global-error"><CircleAlert size={16} /><span>{error}</span><button onClick={() => setError(null)}><X size={15} /></button></div>}
      {newCase ? <NewCase onCreated={created} onCancel={cases.length ? () => setNewCase(false) : undefined} /> : detail ? <Workspace detail={detail} graph={graph} evidence={evidence} timeline={timeline} investigations={investigations} collectors={collectors} analytics={analytics} snapshots={snapshots} snapshotDiff={snapshotDiff} integrity={integrity} notes={notes} assertions={assertions} sourceHealth={sourceHealth} collectorRuns={collectorRuns} rules={rules} findings={findings} monitors={monitors} savedQueries={savedQueries} loading={loading} onRefresh={() => activeId && loadWorkspace(activeId)} /> : <div className="page-loader"><LoaderCircle className="spin" /><span>Opening investigation…</span></div>}
    </div>
  );
}
