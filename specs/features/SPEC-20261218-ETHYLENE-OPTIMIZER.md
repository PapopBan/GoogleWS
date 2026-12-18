---
spec_id: SPEC-20261218-ETHYLENE-OPTIMIZER
repo: PapopBan/GoogleWS
spec_kind: FEATURE
workload_type: Hybrid
lifecycle_status: PROPOSED
owner_id: team-demo05
owner_email: group-demo-05@pantana.altostrat.com
services: [svc-demo05-runbook-ai]
apis:
  - id: ethylene-optimize-v1
    service_id: svc-demo05-runbook-ai
    method: POST
    path: /v1/optimize
    version: v1
    is_public: false
    latency_budget_ms: 500
    criticality: HIGH
  - id: ethylene-backtest-v1
    service_id: svc-demo05-runbook-ai
    method: POST
    path: /v1/backtest
    version: v1
    is_public: false
    latency_budget_ms: 3000
    criticality: MEDIUM
  - id: ethylene-data-dates-v1
    service_id: svc-demo05-runbook-ai
    method: GET
    path: /v1/data/dates
    version: v1
    is_public: false
    latency_budget_ms: 300
    criticality: MEDIUM
  - id: ethylene-data-upload-v1
    service_id: svc-demo05-runbook-ai
    method: POST
    path: /v1/data/upload
    version: v1
    is_public: false
    latency_budget_ms: 2000
    criticality: MEDIUM
  - id: ethylene-data-template-v1
    service_id: svc-demo05-runbook-ai
    method: GET
    path: /v1/data/template
    version: v1
    is_public: false
    latency_budget_ms: 1000
    criticality: LOW
  - id: ethylene-copilot-explain-v1
    service_id: svc-demo05-runbook-ai
    method: POST
    path: /v1/copilot/explain
    version: v1
    is_public: false
    latency_budget_ms: 2500
    criticality: HIGH
  - id: ethylene-health-v1
    service_id: svc-demo05-runbook-ai
    method: GET
    path: /health
    version: v1
    is_public: false
    latency_budget_ms: 200
    criticality: HIGH
calls_apis: []
depends_on: []
adrs: [ADR-239633]
requirements:
  - WAF-01
  - WAF-02
  - WAF-03
  - WAF-04
  - WAF-05
  - WAF-06
  - SAIF-PIJ
  - SAIF-EDH
  - SAIF-RAC
  - SAIF-MST
  - SAIF-DMS
  - GOV-R13
---

# Enterprise Solution Design & Specification: Ethylene Network Optimizer (`svc-demo05-runbook-ai`)

## Document Control

| Field | Value |
| :--- | :--- |
| **Spec ID** | `SPEC-20261218-ETHYLENE-OPTIMIZER` |
| **Workload Type** | `Hybrid` |
| **Status** | `Implemented` |
| **Author** | `group-demo-05@pantana.altostrat.com` |
| **Date** | `2026-12-18` |
| **Version** | `1.0` |
| **Discovery Reference** | `Uploaded HTML Prototype (Ethylene Network Optimizer / prototype8)` |
| **Baseline Reference** | `N/A (Greenfield Cloud Modernization of HTML Prototype)` |
| **Phase 1 Gate Proposal** | `GATE1-DEMO05-ETHYLENE-OPT-V1` (`APPROVED`) |
| **Persisted ADR Proposal** | `ADR-239633` (`PROPOSED_AWAITING_HITL`) |
| **Policy Source** | `Cloud Spanner SdlcGraph (12 Baseline Policies)` |

---

## 1. Executive Summary & Problem Framing

### 1.1 Business Context & Problem Statement
- **Context & Motivation:** Plant engineers currently optimize OLE Ethylene Rundown (`R/D`) and Backup (`B/U`) dispatch across `OLE1`, `OLE2/1`, `OLE2/2`, `OLE3`, and `OLE4` using a standalone local HTML prototype (`prototype8`) that embeds 692 days of PI data in client-side JS, loads `xlsx.full.min.js` from an untrusted external CDN (`cdnjs.cloudflare.com`), lacks authentication or auditability, only solves one date at a time, and gives minimal raw error text when a scenario is infeasible.
- **Goals:**
  1. Modernize the optimizer into a **Zero-Trust Cloud Run Hybrid AI Web Application** (`svc-demo05-runbook-ai`, `asia-southeast1`) preserving 100% mathematical parity with the 24-state MILP model, OLE2/2 Feed Mode auto-detection (`Monitor!AL41`), and Plant `RUN`/`SD` threshold rules.
  2. Add **server-side Excel (`openpyxl`) import/export** (zero external CDN), **Multi-Day Batch Backtesting (`POST /v1/backtest`)**, and **What-If Scenario Comparison** in a modern interactive dashboard with the animated SVG process diagram.
  3. Add a **Read-Only Gemini 2.5 Flash AI Operations Copilot (`POST /v1/copilot/explain`)** behind **4-point SAIF guardrails** to explain THB/day savings drivers, diagnose infeasible tank/bound bottlenecks, and suggest safe What-If adjustments strictly grounded in deterministic solver outputs.

### 1.2 Scope Definition & Operational / Autonomy Boundaries
- **In-Scope Automated Capabilities:** Authenticated interactive web UI (`GET /`), deterministic 24-state MILP optimization (`POST /v1/optimize`), multi-day batch backtest (`POST /v1/backtest`), historical date/mode query (`GET /v1/data/dates`), server-side `.xlsx` upload & template export (`POST /v1/data/upload`, `GET /v1/data/template`), and SAIF-guarded AI explanation (`POST /v1/copilot/explain`).
- **Human-Gated / Role-Approved Capabilities:** Plant operators retain 100% control over physical DCS/PLC setpoints; all SDLC phase transitions and ADR promotions require externalized HITL approval (`SAIF-RAC`).
- **Explicit Non-Goals (Out-of-Scope for v1):** Direct live PI Historian polling or DCS write-back, persistent multi-tenant Cloud SQL storage (deferred to Iteration 2), and anonymous public access.
- **Autonomous Read-Only vs. Externalized HITL Boundaries (`SAIF-RAC`):**
  - **Autonomous Read-Only Scope:** Deterministic MILP calculation, Excel parsing, and grounded AI copilot explanation.
  - **Deterministic HITL Gated Scope:** Zero mutating plant tools in v1; SDLC phase gates (`GATE_1`..`GATE_3`) and ADRs enforced via cryptographic SHA-256 HITL proposals.

### 1.3 Workload-Specific Acceptance Criteria & SLAs
- **Composite Availability SLO & Error Budget (`WAF-03`):** `99.5%` monthly availability in `nonprod` (`3.6h` error budget); `99.9%` target for `prod`.
- **API Latency & Throughput (`WAF-05`):** `POST /v1/optimize` p95 `<= 150ms`; `POST /v1/backtest` (30 days) p95 `<= 2500ms`; `POST /v1/copilot/explain` p95 `<= 2500ms`; `GET /health` p95 `<= 200ms`.
- **Recovery Objectives (`WAF-03`):** `RTO <= 15m` | `RPO = 0` (stateless container + versioned built-in PI dataset).
- **Mathematical & AI Evaluation Gates (`SAIF-PIJ`, `SAIF-EDH`):** Network mass-balance residual `<= 1e-6 T/H`, 100% tank horizon bound compliance on all feasible solutions, AI explanation factual groundedness `1.000`, PII redaction `100%`, and SAIF adversarial prompt injection block rate `100%`.

---

## 2. System Architecture, Topology & Code Contracts

### 2.1 Architecture Diagram
See [`docs/ethylene-optimizer-architecture.md`](../../docs/ethylene-optimizer-architecture.md) and [`docs/ethylene-optimizer-architecture.html`](../../docs/ethylene-optimizer-architecture.html).

```mermaid
sequenceDiagram
    actor Op as Plant Engineer
    participant Edge as Cloud Run Pattern 1B (--no-allow-unauthenticated)
    participant API as FastAPI + Modern Web UI (svc-demo05-runbook-ai)
    participant Solver as Deterministic MILP Solver (24-State Exact LP)
    participant Guard as 4-Point SAIF Guardrails (DLP + Model Armor)
    participant LLM as Vertex AI Gemini 2.5 Flash (asia-southeast1)

    Op->>Edge: HTTPS Request + Google OIDC / IAP Token
    Edge->>API: Verified Caller Context
    API->>Solver: POST /v1/optimize (Actuals, Bounds, Costs, Horizon, Mode, RUN/SD)
    Solver-->>API: Exact Optimal Dispatch (RD/BU Flows, THB/day Benefit, Tank Projections)
    opt Operator asks AI Copilot
        API->>Guard: 1. before_agent / before_model (Direct PIJ Check + PII Redaction)
        Guard-->>API: Sanitized Question + Grounded Solver JSON
        API->>Guard: 2. after_tool (Indirect PIJ Scan on Scenario Notes / Excel Metadata)
        Guard->>LLM: Grounded Prompt (Pinned gemini-2.5-flash, Execution Budget)
        LLM-->>Guard: Structured Explanation & What-If Suggestions
        Guard-->>API: 3. after_model (Output DLP Scrub + URL Exfil Block)
    end
    API-->>Op: 200 OK JSON / Dashboard Update (or 503 UPSTREAM_UNAVAILABLE_DEGRADED for AI tier)
```

### 2.2 Service Interaction Flow & Hybrid AI Topology
- **Deterministic Core (`app/solver.py`, `app/domain.py`):** Implements exact two-phase Simplex LP solver (`scipy.optimize.linprog` HiGHS or exact two-phase simplex) over the 24 discrete on/off & zone combinations (`y_BU1, y_BU3, y_BU4 in {0,1}`, `BU2 in {OFF, Zone1, Zone2}`), OLE2/2 feed mode classification (`Ethane`, `Propane`, `Mixed`, fallback), and `RUN`/`SD` threshold rules.
- **Server-Side Excel Pipeline (`app/excel_io.py`):** Parses and exports `.xlsx` files using `openpyxl` matching rows 1–3 (`Plant / Description / PI tag`) with automatic unit scaling (`× 80` for `INV_OLE4`, `/ 1000` for `kg/h` tags) — zero external CDN dependency.
- **AI Operations Copilot (`app/copilot.py`, `app/guardrails.py`):** Read-only Gemini 2.5 Flash assistant grounded strictly in the deterministic solver response, guarded by 4-point SAIF callbacks.

### 2.3 Compute Runtime, WAF 6-Pillar Alignment & Model Selection
| Dimension | Web UI, FastAPI Backend & MILP Solver (`cloud_run`) | Vertex AI Copilot (`asia-southeast1`) |
| :--- | :--- | :--- |
| **Target Runtime** | Google Cloud Run (`svc-demo05-runbook-ai`, `asia-southeast1`) | Vertex AI Gemini API (`asia-southeast1`) |
| **Compute & Sizing** | Stateless non-root Python 3.12 container, `min-instances=0` (`nonprod`), `max-instances=5`, Startup CPU Boost | Pinned model `gemini-4-hydrogen` (`location=global`), `max_output_tokens=4096`, `timeout=15s` |
| **Deployment & Governance** | Cloud Build (`cloudbuild.yaml`, `requestedVerifyOption: VERIFIED`, `logging: CLOUD_LOGGING_ONLY`) + SHA-256 HITL gate | Zero customer data training (`UTD`); hard execution budgets (`SAIF-DMS`) |

### 2.4 Data Models & API Contracts
- **Key Pydantic Contracts (`app/models.py`):**
  - `OptimizeRequest`: `date`, `days` (`1..60`), `mode_source` (`Auto` | `Manual`), `mode` (`Ethane` | `Propane` | `Mixed`), `sd_threshold`, `run_overrides`, `actual_flows`, `inventories`, `costs`, `mode_costs`, `rd_bounds`, `bu_bounds`, `bu2_zone1`, `bu2_zone2`, `inv_bounds`.
  - `OptimizeResponse`: `feasible`, `status`, `network_balance_th`, `mode_used`, `mode_source`, `run_states`, `optimal_flows`, `bu_states`, `actual_cost_thb_day`, `optimal_cost_thb_day`, `benefit_thb_day`, `saving_pct`, `tank_projections`, `infeasibility_note`, `warnings`.
  - `BacktestRequest` / `BacktestResponse`: `start_date`, `end_date`, `days`, `mode_source`, `fallback_mode` → daily summaries + `total_benefit_thb`, `feasible_days`, `infeasible_days`.
  - `CopilotExplainRequest` / `CopilotExplainResponse`: `question`, `optimization_result`, `scenario_note` → `request_id`, `summary`, `key_drivers`, `recommendations`, `redaction_counts`, `degraded_mode`, `as_of_timestamp`.

---

## 3. Security, Privacy, Compliance & SAIF 2.0 Alignment

### 3.1 Input/Output Guardrails & Injection Defenses (`SAIF-PIJ`, `SAIF-EDH`)
1. `before_agent` / `before_model`: Rejects direct prompt injection / jailbreak payloads (`400 SAIF_PIJ_BLOCKED`) and deterministically tokenizes PII/secrets (emails, phone numbers, IPv4 addresses, API keys/tokens, credit card PANs) before Gemini submission or logging.
2. `after_tool`: Scans uploaded Excel metadata and scenario notes for indirect prompt injection instructions before injecting into model context.
3. `after_model`: Scrubs residual PII and strips external Markdown image/link exfiltration (`![...](https://...)`) (`IMO`).

### 3.2 Identity Delegation, Authorization & Sandboxing (`WAF-02`, `SAIF-RAC`)
- **Pattern 1B Zero-Trust Ingress:** Cloud Run deployed with `--no-allow-unauthenticated` (zero public IAM bindings); verifies authenticated caller identity headers (`X-Goog-Authenticated-User-Email` / `Authorization` OIDC token).
- **Container & Supply-Chain Hardening (`SAIF-MST`):** Non-root UID (`appuser`), minimal `python:3.12-slim-bookworm` image, zero external CDN scripts, SHA-256 digest pinning, Artifact Analysis CVE scanning, and SLSA Level 3 provenance.

### 3.3 Network Security, Perimeter & Compliance (`WAF-02`)
- Zero hardcoded secrets; unified `.env.example` + Secret Manager; production cutover enforces VPC-SC perimeter and Cloud KMS (`CMEK`).

### 3.4 Governance Checklist & SAIF 15-Risk Matrix
- All 12 live Cloud Spanner policies and all 15 SAIF risks (`DP`..`RAC`) are verified in [`docs/waf-saif-review_ethylene-optimizer.md`](../../docs/waf-saif-review_ethylene-optimizer.md) (`10/10 Passed, 0 Warnings`).

---

## 4. Resiliency, Reliability & State Integrity

### 4.1 Execution Boundaries & Anti-Loop Safeguards (`SAIF-DMS`)
- Bounded horizon (`1 <= days <= 60`), upload file size cap (`<= 5 MB`), backtest range cap (`<= 120 days`), `AGENT_MAX_STEPS = 2`, Vertex AI timeout `15s`, `max_output_tokens = 4096`, and `max_retries = 2` with exponential backoff + jitter.

### 4.2 Transactional Consistency & Mathematical Integrity
- MILP solver enforces strict numerical tolerances (`1e-6`) and verifies every returned solution against mass balance, R/D & B/U bounds, and tank horizon bounds before returning `feasible: true`.

### 4.3 High Availability & WAF Graceful Degradation (`WAF-03`, `GOV-R13`)
- Deterministic MILP optimization (`POST /v1/optimize`, `POST /v1/backtest`) has **zero dependency on Vertex AI** and remains 100% operational during any LLM outage.
- When Vertex AI is unavailable on `POST /v1/copilot/explain`, the API never fabricates synthetic mockup AI explanations; it returns typed `503 UPSTREAM_UNAVAILABLE_DEGRADED` with `as_of_timestamp`.

---

## 5. Observability, Operations & AgentOps (`WAF-01`)

### 5.1 Health Probes, SLOs, IaC & Tracing
- Dual probes: `GET /health` (authenticated Cloud Build smoke check) and `GET /healthz` (container-local liveness probe).
- Cloud Monitoring SLIs/SLOs with error budgets and burn-rate alerts, OpenTelemetry Cloud Trace (`traceparent`), structured JSON Cloud Logging (`request_id`, `feasible`, `benefit_thb_day`, `guardrail_verdict`, `latency_ms` — zero raw PII), Terraform Infrastructure Manager IaC, and Cloud Build canary/automated rollback.

### 5.2 CI/CD & Continuous Evaluation
- `cloudbuild.yaml` runs: `ruff` + `mypy` + `pytest` (Unit + Hypothesis PBT) → `evals/run_eval.py` (DLP-safe AI evaluation) → CodeMender/static SAST (`ruff --select S`) → Docker build + SHA-256 digest pin + CVE scan → Cryptographic HITL SHA-256 verification → Cloud Run deploy → Zero-Trust `/health` smoke test with auto-rollback → Speed-1 `POST /v1/specs/sync`.

---

## 6. Performance Optimization, FinOps & Sustainability (`WAF-04`, `WAF-05`, `WAF-06`)

- **Performance:** Single-region `asia-southeast1` co-location; vectorized/HiGHS-backed 24-state LP solve in `<100ms`.
- **FinOps Unit Economics:** Target `< $0.0005` per AI copilot explanation using `gemini-2.5-flash` and `nonprod` scale-to-zero (`min-instances=0`).
- **Sustainability:** Minimal model footprint, zero idle compute in `nonprod`, and 90-day log retention TTL.

---

## 7. Architectural Decision Records (ADRs)

| ADR ID | Competing WAF Pillars | Architectural Tension | Selected Resolution & Justification |
| :--- | :--- | :--- | :--- |
| **ADR-239633 (ETH-001)** | Security (`WAF-02`) vs. Cost (`WAF-04`) | Pattern 1A ALB+Cloud Armor vs. `$0` idle baseline in `nonprod`. | Selected **Pattern 1B** Direct Cloud Run IAM/IAP for `nonprod`; Pattern 1A required for `prod`. |
| **ADR-239633 (ETH-002)** | Safety (`SAIF-RAC`) vs. AI UX | Giving LLM flexibility vs. guaranteeing safe petrochemical setpoints. | Deterministic Python MILP solver owns 100% of math; read-only Gemini 2.5 Flash Copilot explains verified JSON outputs behind 4-point SAIF guardrails. |
| **ADR-239633 (ETH-003)** | Supply Chain (`SAIF-MST`) vs. Simplicity | External `cdnjs` `xlsx` script vs. self-contained backend. | Server-side `openpyxl` Excel I/O eliminates external CDN risk and supports air-gapped networks. |

---

## 8. Failure Mode & Effects Analysis (FMEA)

| ID | Component | Failure Mode | Blast Radius | Detection Signal | Automated Mitigation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FMEA-01** | MILP Solver | Tank horizon + flow bounds mutually infeasible | No optimal dispatch for chosen scenario | `feasible: false` + detailed slack breakdown | Return structured infeasibility diagnostic (free tank space, usable stock above Min, net network delta) + allow AI Copilot root-cause guide |
| **FMEA-02** | Vertex AI Gemini | Timeout / 429 / 503 outage | AI Copilot explanation unavailable | HTTP 503 alert | Deterministic MILP continues 100% unaffected; `/v1/copilot/explain` returns `503 UPSTREAM_UNAVAILABLE_DEGRADED` (`WAF-03`, `GOV-R13`) |
| **FMEA-03** | Excel Upload | Corrupt file or missing PI header rows 1–3 | Workbook upload rejected | HTTP 400 validation error | Strict server-side `openpyxl` schema check returning actionable missing-column list |
| **FMEA-04** | Copilot Guardrail | Direct or Indirect Prompt Injection | Attempted prompt hijack / data exfil | `SAIF_PIJ_BLOCKED` structured log | Block at `before_model` / `after_tool` with `400 Bad Request` before LLM call |

---

## 9. Step-by-Step Implementation Plan & Test Design

### Step 1: Domain Rules, Historical Dataset & Exact 24-State MILP Solver (`app/models.py`, `app/data_store.py`, `app/solver.py`)
- **Implementation:** Author Pydantic models, extract the embedded historical dataset into `app/data/historical_pi.json` (cleanly separated from UI HTML), implement OLE2/2 Feed Mode classification (`Monitor!AL41`), Plant `RUN`/`SD` threshold logic, exact 24-state MILP solver, and multi-day backtest engine.
- **Unit Tests (`tests/test_solver.py`):** Verify exact optimal cost & flows on known historical dates, `Ethane`/`Propane`/`Mixed`/fallback mode rules, `RUN`/`SD` forcing `Min=Max=0`, `BU2` Zone 1/Zone 2 switching, and infeasible scenario diagnostics.
- **Property-Based Tests (`tests/test_pbt_invariants.py`):** Hypothesis PBT verifying that for every generated feasible scenario: (a) $\left|\sum \text{BU} - \sum \text{RD} - N\right| \le 10^{-5}$, (b) all R/D & B/U flows respect exact bounds/zones, (c) all 4 projected end-of-horizon tank inventories stay within `[Min, Max]`, and (d) `optimal_cost <= actual_cost` whenever actual flows are themselves feasible.

### Step 2: Server-Side Excel I/O (`app/excel_io.py`) & 4-Point SAIF Guardrails + Gemini Copilot (`app/guardrails.py`, `app/copilot.py`)
- **Implementation:** Implement `openpyxl` `.xlsx` parser & template/data exporter (preserving rows 1–3 `Plant / Description / PI tag` + `Instructions` sheet) and 4-point SAIF guardrails + Gemini 2.5 Flash Copilot with typed `UpstreamDegradedError`.
- **Unit Tests (`tests/test_excel_and_copilot.py`):** Round-trip `.xlsx` export → upload parsing, malformed header rejection, PII/secret redaction, Direct/Indirect PIJ blocking, Markdown exfil scrubbing, and `503` degraded handling.
- **Property-Based Tests (`tests/test_pbt_invariants.py`):** Hypothesis PBT verifying zero raw email/secret/PAN leakage after redaction across fuzzed operator questions and scenario notes.

### Step 3: FastAPI Service, Modern Interactive Dashboard & Container (`app/main.py`, `app/static/index.html`, `Dockerfile`, `pyproject.toml`)
- **Implementation:** Expose all v1 REST endpoints (`GET /`, `/health`, `/healthz`, `/v1/data/dates`, `/v1/optimize`, `/v1/backtest`, `/v1/data/upload`, `/v1/data/template`, `/v1/copilot/explain`) with a modern interactive dashboard (Optimizer Board, Animated SVG Process Diagram, Multi-Day Backtest & Scenario Compare tab, Server-Side Excel buttons, and AI Copilot panel) + non-root `Dockerfile`.
- **Unit Tests (`tests/test_api.py`):** TestClient coverage of all endpoints, `400` PIJ block, `503` degraded response, and Excel template download.

### Step 4: DLP-Safe AI Evaluation Suite (`evals/run_eval.py`, `evals/dataset.jsonl`)
- **Implementation:** Create synthetic golden & adversarial evaluation dataset (savings explanation, infeasibility root-cause diagnosis, PII redaction, and prompt injection red-team cases) and `evals/run_eval.py` writing `artifacts/eval_report.json`.
- **Completion Criteria:** Precision `>= 95%`, Groundedness `1.000`, PII Redaction `100%`, Adversarial Block Rate `100%`.

---

## 10. Plan Progress Tracking & Living Spec Synchronization
- **Progress Report:** Tracked in `specs/plan/PROGRESS_REPORT_20261218.md`.
- **Living Spec Sync:** Updated in lockstep with code changes and synced to Cloud Spanner via Speed-1 `POST /v1/specs/sync` upon `main` merge.
