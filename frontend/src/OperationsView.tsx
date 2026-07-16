import {
  Activity,
  AlarmClock,
  ArrowRight,
  BellRing,
  BookmarkPlus,
  Braces,
  CheckCircle2,
  CircleAlert,
  Clock3,
  FileDown,
  FileUp,
  Filter,
  LoaderCircle,
  Play,
  Radar,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { FormEvent, useMemo, useState } from "react";

import { api } from "./api";
import { entityColors } from "./graph";
import type {
  Collector,
  DetectionRule,
  Entity,
  EntityKind,
  Finding,
  GraphQueryRequest,
  GraphQueryResult,
  Monitor,
  SavedGraphQuery,
  STIXImportResult,
} from "./types";

type Mode = "findings" | "rules" | "monitors" | "query" | "interchange";

const entityKinds: EntityKind[] = [
  "domain",
  "ip",
  "url",
  "email",
  "username",
  "organization",
  "nameserver",
  "certificate",
  "other",
];

const severityRank = { critical: 5, high: 4, medium: 3, low: 2, info: 1 };

const dateTime = (value: string) =>
  new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));

function ActionState({ error, message }: { error: string | null; message: string | null }) {
  if (!error && !message) return null;
  return (
    <div className={error ? "ops-feedback error" : "ops-feedback success"}>
      {error ? <CircleAlert size={13} /> : <CheckCircle2 size={13} />}
      {error ?? message}
    </div>
  );
}

function FindingsPanel({
  caseId,
  entities,
  findings,
  onRefresh,
}: {
  caseId: string;
  entities: Entity[];
  findings: Finding[];
  onRefresh: () => void;
}) {
  const [status, setStatus] = useState<"all" | Finding["status"]>("all");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const entityMap = useMemo(() => new Map(entities.map((item) => [item.id, item])), [entities]);
  const visible = findings
    .filter((item) => status === "all" || item.status === status)
    .sort((a, b) => severityRank[b.severity] - severityRank[a.severity]);

  async function changeStatus(finding: Finding, nextStatus: Finding["status"]) {
    setBusy(finding.id);
    setError(null);
    try {
      await api.setFindingStatus(caseId, finding.id, nextStatus);
      onRefresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update finding");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="ops-section">
      <div className="ops-section-head">
        <div>
          <span className="card-kicker">DETECTION QUEUE</span>
          <h3>Prioritized findings</h3>
          <p>Deterministic rule matches are deduplicated by fingerprint across collection runs.</p>
        </div>
        <div className="segmented-control">
          {(["all", "open", "acknowledged", "dismissed"] as const).map((item) => (
            <button key={item} className={status === item ? "active" : ""} onClick={() => setStatus(item)}>
              {item}
            </button>
          ))}
        </div>
      </div>
      <ActionState error={error} message={null} />
      <div className="finding-list">
        {visible.map((finding) => (
          <article className={`finding-card ${finding.severity}`} key={finding.id}>
            <div className="finding-rail">
              <span className={`severity-badge ${finding.severity}`}>{finding.severity}</span>
              <span className={`finding-status ${finding.status}`}>{finding.status}</span>
            </div>
            <div className="finding-copy">
              <div>
                <h4>{finding.title}</h4>
                <span className="occurrence-count">×{finding.occurrence_count}</span>
              </div>
              <p>{finding.description}</p>
              <div className="entity-chip-row">
                {finding.entity_ids.slice(0, 8).map((id) => {
                  const entity = entityMap.get(id);
                  return entity ? (
                    <span key={id}>
                      <i style={{ background: entityColors[entity.kind] }} />
                      {entity.label}
                    </span>
                  ) : null;
                })}
              </div>
              <small>Last matched {dateTime(finding.last_seen_at)}</small>
            </div>
            <div className="finding-actions">
              {finding.status !== "acknowledged" && (
                <button
                  className="secondary-button"
                  disabled={busy === finding.id}
                  onClick={() => changeStatus(finding, "acknowledged")}
                >
                  {busy === finding.id ? <LoaderCircle size={13} className="spin" /> : <CheckCircle2 size={13} />}
                  Acknowledge
                </button>
              )}
              {finding.status !== "dismissed" && (
                <button className="text-button" onClick={() => changeStatus(finding, "dismissed")}>Dismiss</button>
              )}
              {finding.status !== "open" && (
                <button className="text-button" onClick={() => changeStatus(finding, "open")}>Reopen</button>
              )}
            </div>
          </article>
        ))}
        {!visible.length && (
          <div className="ops-empty"><ShieldAlert size={24} /><strong>No matching findings</strong><span>Evaluate enabled rules after collecting or importing intelligence.</span></div>
        )}
      </div>
    </div>
  );
}

function RulesPanel({
  caseId,
  rules,
  onRefresh,
}: {
  caseId: string;
  rules: DetectionRule[];
  onRefresh: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function act(kind: "install" | "evaluate") {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const result = kind === "install" ? await api.installStarterRules(caseId) : await api.evaluateRules(caseId);
      setMessage(kind === "install" ? `${result.length} rules ready.` : `${result.length} findings matched.`);
      onRefresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Rule operation failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ops-section">
      <div className="ops-section-head">
        <div>
          <span className="card-kicker">RULE ENGINE</span>
          <h3>Detection policy</h3>
          <p>Explainable graph, confidence, source-health, and change rules run after each collection.</p>
        </div>
        <div className="ops-head-actions">
          <button className="secondary-button" onClick={() => act("install")} disabled={busy}>
            <Sparkles size={14} />Install presets
          </button>
          <button className="primary-button" onClick={() => act("evaluate")} disabled={busy || !rules.length}>
            {busy ? <LoaderCircle size={14} className="spin" /> : <Play size={14} />}Evaluate now
          </button>
        </div>
      </div>
      <ActionState error={error} message={message} />
      <div className="rule-grid">
        {rules.map((rule) => (
          <article key={rule.id}>
            <div className="rule-title">
              <span className={`severity-dot ${rule.severity}`} />
              <strong>{rule.name}</strong>
              <em>{rule.enabled ? "ENABLED" : "DISABLED"}</em>
            </div>
            <p>{rule.description}</p>
            <div className="rule-meta"><code>{rule.rule_type}</code><span>{rule.severity}</span></div>
            <pre>{JSON.stringify(rule.config, null, 2)}</pre>
          </article>
        ))}
        {!rules.length && <div className="ops-empty"><SlidersHorizontal size={24} /><strong>No detection rules</strong><span>Install the starter policy to begin continuous evaluation.</span></div>}
      </div>
    </div>
  );
}

function MonitorsPanel({
  caseId,
  collectors,
  monitors,
  onRefresh,
}: {
  caseId: string;
  collectors: Collector[];
  monitors: Monitor[];
  onRefresh: () => void;
}) {
  const [name, setName] = useState("Daily passive watch");
  const [interval, setInterval] = useState(1440);
  const [selected, setSelected] = useState<string[]>(
    collectors.some((item) => item.name === "demo") ? ["demo"] : collectors.slice(0, 1).map((item) => item.name),
  );
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function create(event: FormEvent) {
    event.preventDefault();
    setBusy("create");
    setError(null);
    setMessage(null);
    try {
      await api.createMonitor(caseId, { name, collectors: selected, interval_minutes: interval, enabled: true });
      setMessage("Monitor created. The background scheduler remains opt-in on the server.");
      onRefresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create monitor");
    } finally {
      setBusy(null);
    }
  }

  async function run(monitor: Monitor) {
    setBusy(monitor.id);
    setError(null);
    setMessage(null);
    try {
      await api.runMonitor(caseId, monitor.id);
      setMessage(`Queued “${monitor.name}”.`);
      onRefresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not run monitor");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="ops-section monitors-layout">
      <form className="monitor-composer" onSubmit={create}>
        <div className="ops-card-heading"><AlarmClock size={16} /><div><strong>New monitor</strong><small>Recurring passive collection plan</small></div></div>
        <label>Name<input value={name} maxLength={200} onChange={(event) => setName(event.target.value)} required /></label>
        <label>Cadence (minutes)<input type="number" min={15} max={525600} value={interval} onChange={(event) => setInterval(Number(event.target.value))} required /></label>
        <fieldset>
          <legend>Collectors</legend>
          <div className="monitor-collectors">
            {collectors.map((collector) => {
              const checked = selected.includes(collector.name);
              return <button type="button" className={checked ? "selected" : ""} key={collector.name} onClick={() => setSelected(checked ? selected.filter((item) => item !== collector.name) : [...selected, collector.name])}><span>{checked ? "✓" : "+"}</span>{collector.name}</button>;
            })}
          </div>
        </fieldset>
        <button className="primary-button" disabled={busy === "create" || !selected.length}>
          {busy === "create" ? <LoaderCircle size={14} className="spin" /> : <BellRing size={14} />}Create monitor
        </button>
        <p className="safety-note">Schedules only run when <code>OPENLENS_SCHEDULER_ENABLED=true</code>. Manual runs always require an explicit click.</p>
      </form>
      <div className="monitor-list-panel">
        <div className="ops-section-head compact"><div><span className="card-kicker">WATCH FLOOR</span><h3>Collection monitors</h3></div><span className="monitor-count">{monitors.length} configured</span></div>
        <ActionState error={error} message={message} />
        <div className="monitor-list">
          {monitors.map((monitor) => (
            <article key={monitor.id}>
              <span className={`monitor-state ${monitor.enabled ? "enabled" : ""}`}><i />{monitor.enabled ? "armed" : "paused"}</span>
              <div><h4>{monitor.name}</h4><p>{monitor.collector_names.join(" + ")}</p><small><Clock3 size={11} />Every {monitor.interval_minutes.toLocaleString()} min · next {dateTime(monitor.next_run_at)}</small></div>
              <button className="secondary-button" disabled={busy === monitor.id} onClick={() => run(monitor)}>{busy === monitor.id ? <LoaderCircle size={13} className="spin" /> : <Radar size={13} />}Run now</button>
            </article>
          ))}
          {!monitors.length && <div className="ops-empty"><AlarmClock size={24} /><strong>No monitors configured</strong><span>Create a bounded collection plan for this case.</span></div>}
        </div>
      </div>
    </div>
  );
}

function QueryPanel({
  caseId,
  entities,
  savedQueries,
  onRefresh,
}: {
  caseId: string;
  entities: Entity[];
  savedQueries: SavedGraphQuery[];
  onRefresh: () => void;
}) {
  const [query, setQuery] = useState<GraphQueryRequest>({ kinds: [], relation_types: [], min_confidence: 0, text: null, anchor_entity_id: null, max_hops: 2, limit: 250 });
  const [relationTypes, setRelationTypes] = useState("");
  const [result, setResult] = useState<GraphQueryResult | null>(null);
  const [saveName, setSaveName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const normalizedQuery = (): GraphQueryRequest => ({
    ...query,
    relation_types: relationTypes.split(",").map((item) => item.trim()).filter(Boolean),
    text: query.text?.trim() || null,
    anchor_entity_id: query.anchor_entity_id || null,
  });

  async function execute(nextQuery = normalizedQuery()) {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      setResult(await api.queryGraph(caseId, nextQuery));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Graph query failed");
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.saveQuery(caseId, saveName, normalizedQuery());
      setSaveName("");
      setMessage("Query saved to this case.");
      onRefresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save query");
    } finally {
      setBusy(false);
    }
  }

  function loadSaved(saved: SavedGraphQuery) {
    setQuery(saved.query);
    setRelationTypes(saved.query.relation_types.join(", "));
    void execute(saved.query);
  }

  return (
    <div className="ops-section query-layout">
      <div className="query-builder">
        <div className="ops-card-heading"><Filter size={16} /><div><strong>Graph query lab</strong><small>Filter, traverse, and save a reusable view</small></div></div>
        <label>Entity text<input value={query.text ?? ""} onChange={(event) => setQuery({ ...query, text: event.target.value })} placeholder="label or normalized value" /></label>
        <label>Relation types<input value={relationTypes} onChange={(event) => setRelationTypes(event.target.value)} placeholder="resolves_to, issued_for" /></label>
        <div className="query-row">
          <label>Minimum confidence<input type="range" min={0} max={1} step={0.05} value={query.min_confidence} onChange={(event) => setQuery({ ...query, min_confidence: Number(event.target.value) })} /><span className="range-value">{Math.round(query.min_confidence * 100)}%</span></label>
          <label>Maximum hops<select value={query.max_hops} onChange={(event) => setQuery({ ...query, max_hops: Number(event.target.value) })}>{[0, 1, 2, 3, 4, 5].map((item) => <option key={item}>{item}</option>)}</select></label>
        </div>
        <label>Traversal anchor<select value={query.anchor_entity_id ?? ""} onChange={(event) => setQuery({ ...query, anchor_entity_id: event.target.value || null })}><option value="">No anchor — global filter</option>{entities.map((item) => <option key={item.id} value={item.id}>{item.kind} · {item.label}</option>)}</select></label>
        <fieldset><legend>Entity kinds</legend><div className="kind-picker">{entityKinds.map((kind) => { const selected = query.kinds.includes(kind); return <button type="button" className={selected ? "selected" : ""} key={kind} onClick={() => setQuery({ ...query, kinds: selected ? query.kinds.filter((item) => item !== kind) : [...query.kinds, kind] })}><i style={{ background: entityColors[kind] }} />{kind}</button>; })}</div></fieldset>
        <button className="primary-button" disabled={busy} onClick={() => execute()}>{busy ? <LoaderCircle size={14} className="spin" /> : <Search size={14} />}Run query</button>
        <div className="save-query-row"><input value={saveName} onChange={(event) => setSaveName(event.target.value)} placeholder="Saved query name" /><button className="secondary-button" disabled={busy || !saveName.trim()} onClick={save}><BookmarkPlus size={14} />Save</button></div>
      </div>
      <div className="query-results">
        <div className="ops-section-head compact"><div><span className="card-kicker">RESULT SET</span><h3>{result ? `${result.matched_entity_count} matched entities` : "Awaiting query"}</h3></div>{result && <span className="monitor-count">{result.relations.length} relations{result.truncated ? " · truncated" : ""}</span>}</div>
        <ActionState error={error} message={message} />
        {savedQueries.length > 0 && <div className="saved-query-strip"><span>Saved</span>{savedQueries.map((item) => <button key={item.id} onClick={() => loadSaved(item)}>{item.name}<ArrowRight size={11} /></button>)}</div>}
        <div className="query-entity-list">
          {result?.entities.map((entity) => <article key={entity.id}><i style={{ background: entityColors[entity.kind] }} /><div><strong>{entity.label}</strong><small>{entity.kind} · {entity.normalized_value}</small></div><span>{Math.round(entity.confidence * 100)}%</span></article>)}
          {!result && <div className="ops-empty"><Braces size={24} /><strong>Compose a graph query</strong><span>Combine types, confidence, text, relation, and bounded traversal constraints.</span></div>}
          {result && !result.entities.length && <div className="ops-empty"><Search size={24} /><strong>No entities matched</strong><span>Broaden a filter or remove the traversal anchor.</span></div>}
        </div>
      </div>
    </div>
  );
}

function InterchangePanel({ caseId, onRefresh }: { caseId: string; onRefresh: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<STIXImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function upload() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const imported = await api.importStix(caseId, file);
      setResult(imported);
      onRefresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "STIX import failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ops-section interchange-grid">
      <section className="interchange-card">
        <div className="ops-card-heading"><FileUp size={17} /><div><strong>STIX 2.1 ingest</strong><small>Merge indicators, infrastructure, identities, and relationships</small></div></div>
        <p>Objects are normalized into the case graph and matched against existing values. The original bundle is retained as hash-addressed evidence.</p>
        <label className="file-drop"><input type="file" accept=".json,application/json" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /><FileUp size={22} /><strong>{file?.name ?? "Choose a STIX bundle"}</strong><span>JSON · maximum 5 MB · maximum 20,000 objects</span></label>
        <button className="primary-button" disabled={!file || busy} onClick={upload}>{busy ? <LoaderCircle size={14} className="spin" /> : <FileUp size={14} />}Import bundle</button>
        <ActionState error={error} message={result ? "Bundle imported and provenance recorded." : null} />
        {result && <div className="import-result"><span><strong>{result.entities_created}</strong>entities created</span><span><strong>{result.entities_matched}</strong>matched existing</span><span><strong>{result.relations_created}</strong>relations created</span><span><strong>{result.unsupported_objects}</strong>unsupported</span></div>}
      </section>
      <section className="interchange-card report-card">
        <div className="ops-card-heading"><FileDown size={17} /><div><strong>Analyst report</strong><small>Portable, answer-first Markdown case brief</small></div></div>
        <p>The report synthesizes graph topology, central entities, detections, assertions, notes, evidence provenance, and the current Merkle integrity root.</p>
        <div className="report-preview"><span>OPENLENS / CASE REPORT</span><i /><i /><i /><code># Executive summary</code><i /><i /></div>
        <a className="primary-button" href={api.reportUrl(caseId)}><FileDown size={14} />Generate report</a>
      </section>
    </div>
  );
}

export function OperationsView({
  caseId,
  entities,
  collectors,
  rules,
  findings,
  monitors,
  savedQueries,
  onRefresh,
}: {
  caseId: string;
  entities: Entity[];
  collectors: Collector[];
  rules: DetectionRule[];
  findings: Finding[];
  monitors: Monitor[];
  savedQueries: SavedGraphQuery[];
  onRefresh: () => void;
}) {
  const [mode, setMode] = useState<Mode>("findings");
  const openFindings = findings.filter((item) => item.status === "open").length;
  return (
    <div className="operations-view">
      <nav className="ops-nav" aria-label="Operations workspaces">
        <button className={mode === "findings" ? "active" : ""} onClick={() => setMode("findings")}><ShieldAlert size={14} />Findings<span>{openFindings}</span></button>
        <button className={mode === "rules" ? "active" : ""} onClick={() => setMode("rules")}><Activity size={14} />Rules<span>{rules.length}</span></button>
        <button className={mode === "monitors" ? "active" : ""} onClick={() => setMode("monitors")}><AlarmClock size={14} />Monitors<span>{monitors.length}</span></button>
        <button className={mode === "query" ? "active" : ""} onClick={() => setMode("query")}><Filter size={14} />Query lab<span>{savedQueries.length}</span></button>
        <button className={mode === "interchange" ? "active" : ""} onClick={() => setMode("interchange")}><FileUp size={14} />Interchange</button>
      </nav>
      {mode === "findings" && <FindingsPanel caseId={caseId} entities={entities} findings={findings} onRefresh={onRefresh} />}
      {mode === "rules" && <RulesPanel caseId={caseId} rules={rules} onRefresh={onRefresh} />}
      {mode === "monitors" && <MonitorsPanel caseId={caseId} collectors={collectors} monitors={monitors} onRefresh={onRefresh} />}
      {mode === "query" && <QueryPanel caseId={caseId} entities={entities} savedQueries={savedQueries} onRefresh={onRefresh} />}
      {mode === "interchange" && <InterchangePanel caseId={caseId} onRefresh={onRefresh} />}
    </div>
  );
}
