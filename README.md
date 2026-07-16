# OpenLens

OpenLens is an open-source, evidence-first OSINT investigation workbench. It turns public
identifiers into a traceable entity graph while retaining the source, collection time,
confidence, raw observation, and SHA-256 integrity fingerprint for every piece of evidence.

![OpenLens status](https://img.shields.io/badge/status-alpha-75e6c1)
![License](https://img.shields.io/badge/license-MIT-69b7ff)
![Collection mode](https://img.shields.io/badge/collection-passive-75e6c1)

![OpenLens Operations console showing prioritized OSINT findings](docs/images/openlens-operations.png)

*The Operations console combines explainable detections, finding triage, scheduled monitors,
saved graph queries, STIX interchange, and report generation in one case workspace.*

## What works today

- Case management with domain, IP, email, URL, and username seeds
- Strict normalization and validation at the collection boundary
- Passive DNS-over-HTTPS, RDAP, and certificate-transparency collectors
- An offline deterministic collector for demos, tests, and product evaluation
- Entity deduplication, typed relations, confidence scores, and source failure isolation
- Interactive relationship graph, evidence explorer, investigation timeline, and source drill-down
- Graph analytics with PageRank, degree and betweenness centrality, connected components,
  articulation points, topology density, and shortest-path tracing
- Per-seed collector telemetry with latency, success rate, record counts, and source error history
- Analyst notebooks with structured hypotheses, confirmed/rejected assertions, rationale, and
  evidence links
- Immutable investigation snapshots with graph hashes and automatic change diffs
- SHA-256 Merkle integrity manifests and standards-based STIX 2.1 exchange bundles
- Case-scoped detection rules with deduplicated findings, severity, occurrence tracking, and triage
- Opt-in scheduled monitors plus explicit manual runs for bounded continuous collection
- A graph query lab with type, confidence, text, relation, and hop-constrained traversal filters
- Saved graph queries, STIX 2.1 ingestion, and evidence-linked Markdown analyst reports
- JSON case bundles, CSV evidence tables, and bidirectional threat-intelligence interchange
- Case-scoped audit events and content integrity hashes
- SQLite for zero-configuration use; SQLAlchemy keeps the data layer PostgreSQL-ready
- Docker Compose deployment and documented plugin interface

## Safety and intended use

OpenLens is designed for lawful research using public data: defensive security, due diligence,
journalism, brand protection, and threat intelligence. The built-in collectors are passive and
query documented public services. The application intentionally does **not** include credential
attacks, stealth, CAPTCHA bypass, private-data brokers, intrusive port scanning, or arbitrary URL
fetching.

You are responsible for authorization, local law, source terms, and data-retention obligations.
Do not use OpenLens to harass people, evade access controls, or collect data you are not permitted
to process. See [SECURITY.md](SECURITY.md) for operational guidance.

## Quick start with Docker

Requirements: Docker Desktop with Compose.

```bash
docker compose up --build
```

Open:

- Workbench: <http://localhost:8080>
- API documentation: <http://localhost:8000/docs>
- Health check: <http://localhost:8000/api/health>

Data is stored in the named `openlens-data` volume.

## Local development

Requirements: Python 3.11+ and Node.js 22.12+.

Backend (PowerShell):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\uvicorn app.main:app --reload
```

Frontend, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

The Vite development server proxies `/api` to `http://127.0.0.1:8000`.

## Architecture

```mermaid
flowchart TD
    UI["React investigation workbench"] --> API["FastAPI case API"]
    API --> ORCH["Bounded collection orchestrator"]
    ORCH --> SOURCES["Passive DNS / RDAP / CT / offline demo"]
    ORCH --> PIPE["Normalization + evidence pipeline"]
    PIPE --> DB["SQLAlchemy case graph"]
    DB --> ANALYTICS["Topology + path + snapshot analytics"]
    DB --> RULES["Detection rule engine"]
    SCHED["Opt-in monitor scheduler"] --> ORCH
    STIX["STIX 2.1 ingest"] --> PIPE
    ANALYTICS --> REPORT["Reports + JSON / CSV / STIX exports"]
    RULES --> UI
    REPORT --> UI
```

The core records are `Case`, `Seed`, `Investigation`, `Entity`, `Relation`, `Evidence`,
`DetectionRule`, `Finding`, `Monitor`, `SavedGraphQuery`, and `AuditEvent`. Relations reference the
evidence records that support them. Repeated observations update an entity's last-seen time and
confidence rather than creating duplicate graph nodes. Findings use stable fingerprints, so a
recurring signal increments its occurrence count instead of flooding the analyst queue.

## API overview

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/collectors` | Discover installed sources and supported inputs |
| `POST` | `/api/cases` | Create a case with optional seeds |
| `POST` | `/api/cases/{id}/seeds` | Add a typed, validated seed |
| `POST` | `/api/cases/{id}/investigations` | Run selected collectors |
| `GET` | `/api/cases/{id}/graph` | Read normalized entities and relations |
| `GET` | `/api/cases/{id}/evidence` | Search and filter evidence |
| `GET` | `/api/cases/{id}/timeline` | Read audit and evidence events |
| `GET` | `/api/cases/{id}/analytics` | Calculate graph topology and centrality metrics |
| `GET` | `/api/cases/{id}/path` | Find the shortest relationship chain between two entities |
| `GET` | `/api/cases/{id}/source-health` | Inspect collector reliability and latency |
| `POST` | `/api/cases/{id}/notes` | Record an analyst observation or caveat |
| `POST` | `/api/cases/{id}/assertions` | Add a structured, evidence-linked analyst claim |
| `GET` | `/api/cases/{id}/snapshots/diff` | Compare the latest graph snapshots |
| `GET` | `/api/cases/{id}/integrity` | Generate an evidence Merkle manifest |
| `POST` | `/api/cases/{id}/rules/evaluate` | Evaluate enabled detection rules |
| `GET` | `/api/cases/{id}/findings` | Read the deduplicated finding queue |
| `POST` | `/api/cases/{id}/monitors` | Create an opt-in recurring collection plan |
| `POST` | `/api/cases/{id}/query` | Execute a constrained graph query |
| `POST` | `/api/cases/{id}/saved-queries` | Persist a reusable graph view |
| `POST` | `/api/cases/{id}/import/stix` | Ingest and merge a STIX 2.1 bundle |
| `GET` | `/api/cases/{id}/report.md` | Generate a Markdown analyst report |
| `GET` | `/api/cases/{id}/export.json` | Export a versioned case bundle |
| `GET` | `/api/cases/{id}/evidence.csv` | Export a flat evidence table |
| `GET` | `/api/cases/{id}/export.stix.json` | Export a STIX 2.1 bundle |

FastAPI exposes the full OpenAPI contract at `/docs` and `/openapi.json`.

## Continuous monitoring

Monitor definitions are safe to create while the scheduler is off. Manual monitor runs remain
available from the Operations view. To enable automatic due-monitor execution, explicitly set:

```dotenv
OPENLENS_SCHEDULER_ENABLED=true
OPENLENS_SCHEDULER_POLL_SECONDS=30
```

The scheduler creates ordinary investigations, so source isolation, rate spacing, provenance,
snapshots, rule evaluation, and audit events apply exactly as they do to a manual collection.

## Adding a collector

Collectors live in `backend/app/collectors`. Each adapter declares its supported entity kinds and
returns normalized discoveries without writing to the database:

```python
class MyCollector(Collector):
    name = "my_source"
    description = "What public source this queries"
    supported_kinds = frozenset({EntityKind.DOMAIN})
    passive = True

    async def collect(self, kind, normalized_value, client):
        return CollectorResult(
            entities=[DiscoveredEntity(EntityKind.DOMAIN, normalized_value)],
            evidence=[CollectedEvidence(
                title="Public observation",
                summary="What the source established",
                raw_data={"field": "value"},
                source_url="https://source.example/record",
            )],
        )
```

Register an instance in `collectors/registry.py`. Adapters should use the injected HTTP client,
must not accept arbitrary destination URLs, should retain only relevant response fields, and must
document API-key or terms-of-use requirements.

## Tests and quality checks

```powershell
cd backend
.\.venv\Scripts\ruff check app tests
.\.venv\Scripts\pytest --cov=app

cd ..\frontend
npm test
npm run build
```

## Roadmap

- Alembic migrations and first-class PostgreSQL deployment
- Investigator accounts, case-level RBAC, and encrypted secret storage
- Per-host and per-provider token-bucket rate policies
- Evidence review states, assignment, and multi-analyst finding workflows
- Additional compatibility adapters for MISP, TAXII, and common graph formats
- Optional object storage for captures and a signed evidence manifest

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before proposing a source
adapter or schema change.

## License

MIT — see [LICENSE](LICENSE).
