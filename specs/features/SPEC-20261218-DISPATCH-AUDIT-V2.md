---
spec_id: SPEC-20261218-DISPATCH-AUDIT-V2
repo: PapopBan/GoogleWS
spec_kind: FEATURE
workload_type: Hybrid
lifecycle_status: PROPOSED
owner_id: team-demo05
owner_email: group-demo-05@pantana.altostrat.com
services: [svc-demo05-googlews]
apis:
  - id: ethylene-dispatch-propose-v2
    service_id: svc-demo05-googlews
    method: POST
    path: /v1/dispatch/propose
    version: v2
    is_public: false
    latency_budget_ms: 400
    criticality: HIGH
  - id: ethylene-dispatch-audit-v2
    service_id: svc-demo05-googlews
    method: GET
    path: /v1/dispatch/audit
    version: v2
    is_public: false
    latency_budget_ms: 250
    criticality: MEDIUM
calls_apis:
  - service_id: svc-demo05-googlews
    api_id: ethylene-optimize-v1
    call_mode: SYNC_HTTP
    criticality: HIGH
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

# Enterprise Solution Design & Specification: v2 Idempotent Dispatch Escalation, Audit Summary & Animated SVG Process Diagram (`svc-demo05-googlews`)

## Document Control

| Field | Value |
| :--- | :--- |
| **Spec ID** | `SPEC-20261218-DISPATCH-AUDIT-V2` |
| **Workload Type** | `Hybrid` |
| **Status** | `Implemented` |
| **Author** | `group-demo-05@pantana.altostrat.com` |
| **Date** | `2026-12-18` |
| **Version** | `2.0` |
| **Discovery Reference** | `Iteration 2 Enhancement on Deployed v1 (PapopBan/GoogleWS)` |
| **Baseline Reference** | `specs/features/SPEC-20261218-ETHYLENE-OPTIMIZER.md` |
| **Phase 1 Gate Proposal** | `GATE1-DEMO05-GOOGLEWS-V2` (`APPROVED`) |
| **Policy Source** | `Cloud Spanner SdlcGraph (12 Baseline Policies)` |

---

## 1. Executive Summary & Problem Framing

### 1.1 Business Context & Problem Statement
- **Context & Motivation:** After deploying v1 of the Ethylene Network Optimizer (`svc-demo05-googlews`), plant engineers need (1) a governed, duplicate-safe way to formally submit an optimal dispatch proposal for shift handover / supervisor escalation with an auditable summary, and (2) an interactive visual **Animated SVG Process Diagram** (OLE1, OLE4, OLE2, OLE3 columns, tanks, Min/Max/Projected level markers, and animated pipes) directly inside the Cloud Run dashboard without breaking any v1 APIs.
- **Goals:**
  1. Add `POST /v1/dispatch/propose` with mandatory `X-Idempotency-Key` duplicate-request protection, deterministic feasibility/safety-cap checks, and automatic `SUPERVISOR_ESCALATION` classification (`benefit_thb_day > 250,000` or any plant in `SD` state).
  2. Add `GET /v1/dispatch/audit` returning aggregate audit telemetry (total proposals, deduplicated replays, escalated count, total projected THB/day savings, and sanitized proposal history).
  3. Add the **Interactive Animated SVG Process Diagram** (Actual vs. Optimal view toggle) and Dispatch Proposal/Audit panel to `app/static/index.html` with zero external CDN dependencies.

### 1.2 Scope Definition & Operational / Autonomy Boundaries
- **In-Scope Automated Capabilities:** Deterministic proposal validation, `X-Idempotency-Key` deduplication, escalation tiering, sanitized audit summary, animated SVG rendering, and `gemini-4-hydrogen` (`location=global`, `max_output_tokens=4096`) Copilot integration.
- **Human-Gated / Role-Approved Capabilities:** Proposals flagged `SUPERVISOR_ESCALATION` require human shift-supervisor sign-off before manual DCS application; zero autonomous DCS/PLC writes (`SAIF-RAC`).
- **Explicit Non-Goals:** Direct DCS write-back, altering v1 `/v1/optimize` mathematical parity, or adding external CDN libraries.

### 1.3 Workload-Specific Acceptance Criteria & SLAs
- **Availability SLO & Error Budget (`WAF-03`):** `99.5%` monthly (`nonprod`), `99.9%` (`prod`).
- **Latency (`WAF-05`):** `POST /v1/dispatch/propose` p95 `<= 400ms`; `GET /v1/dispatch/audit` p95 `<= 250ms`.
- **Recovery Objectives (`WAF-03`):** `RTO <= 15m` | `RPO = 0` (stateless non-prod proposal ledger; persistent DB upgrade path documented for `prod`).
- **Idempotency & Safety Gates (`SAIF-RAC`, `SAIF-EDH`):** 100% deduplication on repeated `X-Idempotency-Key` (replays return identical `proposal_id` with `deduplicated: true` without double-counting), 100% rejection (`400`) of infeasible proposals or missing/invalid `X-Idempotency-Key`, and 100% PII redaction on operator notes.

---

## 2. System Architecture, Topology & Code Contracts

### 2.1 Architecture Diagram
See [`docs/ethylene-optimizer-architecture.md`](../../docs/ethylene-optimizer-architecture.md).

```mermaid
sequenceDiagram
    actor Op as Plant Engineer
    participant Edge as Cloud Run Pattern 1B (--no-allow-unauthenticated)
    participant API as FastAPI Runtime (svc-demo05-googlews)
    participant Store as Idempotent Dispatch Audit Ledger
    participant Guard as 4-Point SAIF Guardrails (DLP + PIJ)

    Op->>Edge: POST /v1/dispatch/propose (X-Idempotency-Key + Optimization Result + Operator Note)
    Edge->>API: Verified Caller Context
    API->>Guard: Sanitize operator_note (before_model PIJ + DLP Redaction)
    Guard-->>API: Clean Note + Redaction Counts
    API->>Store: Lookup X-Idempotency-Key
    alt Key Already Seen
        Store-->>API: Existing DispatchProposalRecord (deduplicated=true)
    else New Key
        API->>API: Deterministic Feasibility & Safety Cap Check (STANDARD vs SUPERVISOR_ESCALATION)
        API->>Store: Append Immutable Audit Record
    end
    API-->>Op: 200 OK DispatchProposalResponse
```

### 2.2 Service Interaction Flow & Hybrid AI Topology
- **Idempotent Ledger (`app/dispatch_audit.py`):** Thread-safe in-memory ledger keyed by `X-Idempotency-Key` storing sanitized `DispatchProposalRecord` entries, tracking `deduplicated_hits`, and computing `DispatchAuditSummary` for `GET /v1/dispatch/audit`.
- **Animated SVG Process Diagram (`app/static/index.html`):** Pure client-side SVG rendering OLE1, OLE4, OLE2 (`OLE2/1` + `OLE2/2`), and OLE3 distillation columns, storage tanks (`Min`/`Max` dashed lines, current fill, projected end-of-horizon marker), and animated flowing pipes to `GC ETHYLENE NETWORK` driven by live `/v1/optimize` JSON.

### 2.3 Compute Runtime, WAF 6-Pillar Alignment & Model Selection
| Dimension | FastAPI Backend, MILP Solver & Audit Ledger (`cloud_run`) | Vertex AI Copilot (`global`) |
| :--- | :--- | :--- |
| **Target Runtime** | Google Cloud Run (`svc-demo05-googlews`, `asia-southeast1`) | Vertex AI Gemini API (`global`) |
| **Compute & Sizing** | Stateless non-root Python 3.12 container, `min-instances=0`, `max-instances=5`, Startup CPU Boost | Pinned `gemini-4-hydrogen`, `max_output_tokens=4096`, `timeout=15s` |
| **Deployment & Governance** | Cloud Build (`cloudbuild.yaml`, `requestedVerifyOption: VERIFIED`, `logging: CLOUD_LOGGING_ONLY`) + SHA-256 HITL gate | Zero customer data training (`UTD`); hard execution budgets (`SAIF-DMS`) |

### 2.4 Data Models & API Contracts
- **`POST /v1/dispatch/propose`:**
  - **Required Header:** `X-Idempotency-Key` (`8..128` chars; missing/blank returns `400`).
  - **Request (`DispatchProposalRequest`):** `optimization_result: OptimizeResponse`, `operator_note: str = ""` (`<= 500` chars).
  - **Response (`DispatchProposalResponse`):** `proposal_id`, `idempotency_key`, `deduplicated: bool`, `escalation_tier: Literal["STANDARD", "SUPERVISOR_ESCALATION"]`, `escalation_reasons: list[str]`, `date`, `mode_used`, `benefit_thb_day`, `sanitized_note`, `created_at`.
  - **Error Contracts:** `400` if `X-Idempotency-Key` missing, `optimization_result.feasible` is `False`, or `operator_note` triggers `SAIF_PIJ_BLOCKED`.
- **`GET /v1/dispatch/audit`:**
  - **Response (`DispatchAuditSummary`):** `total_proposals`, `deduplicated_replays`, `supervisor_escalations`, `total_projected_benefit_thb_day`, `proposals: list[DispatchProposalResponse]`.

---

## 3. Security, Privacy, Compliance & SAIF 2.0 Alignment

### 3.1 Input/Output Guardrails & Injection Defenses (`SAIF-PIJ`, `SAIF-EDH`)
- Every `operator_note` passes through `before_model_guardrail` (Direct PIJ block + deterministic PII/secret tokenization) before persisting into the audit ledger (`SAIF-EDH`, `SAIF-PIJ`).
- `after_tool_callback` and `after_model_callback` remain enforced on `/v1/copilot/explain` with `gemini-4-hydrogen`.

### 3.2 Identity Delegation, Authorization & Sandboxing (`WAF-02`, `SAIF-RAC`)
- Pattern 1B Zero-Trust Cloud Run (`--no-allow-unauthenticated`, zero public IAM), end-user identity propagation (`User Auth` / `X-Goog-Authenticated-User-Email`), deterministic policy caps (`SUPERVISOR_ESCALATION` > `250,000 THB/day` or `SD` plant), and externalized HITL approval gates (`SAIF-RAC`).

### 3.3 Network Security, Perimeter & Compliance (`WAF-02`)
- Zero external CDN scripts, zero hardcoded secrets, non-root container (`appuser`), SLSA L3 provenance, and documented VPC-SC + Cloud KMS (`CMEK`) upgrade path for `prod`.

### 3.4 Governance Checklist & SAIF 15-Risk Matrix
- Verified in [`docs/waf-saif-review_ethylene-optimizer.md`](../../docs/waf-saif-review_ethylene-optimizer.md) (`10/10 Passed, 0 Warnings`, covering all 12 Spanner policies and all 15 SAIF risks `DP`..`RAC`).

---

## 4. Resiliency, Reliability & State Integrity

### 4.1 Execution Boundaries & Anti-Loop Safeguards (`SAIF-DMS`)
- Audit ledger capped at `500` retained entries (FIFO eviction) to prevent unbounded memory growth; `operator_note <= 500` chars; `X-Idempotency-Key <= 128` chars.

### 4.2 Idempotency & Transactional Consistency
- Thread-safe `threading.Lock` around `X-Idempotency-Key` check-and-insert guarantees exactly-once proposal recording under concurrent retries.

### 4.3 High Availability & WAF Graceful Degradation (`WAF-03`, `GOV-R13`)
- All v1 & v2 deterministic endpoints (`/v1/optimize`, `/v1/backtest`, `/v1/dispatch/propose`, `/v1/dispatch/audit`) run with zero LLM dependency; `/v1/copilot/explain` degrades transparently (`503 UPSTREAM_UNAVAILABLE_DEGRADED`) if Vertex AI is unavailable.

---

## 5. Observability, Operations & AgentOps (`WAF-01`)

### 5.1 Health Probes, SLOs, IaC & Tracing
- Dual `/health` + `/healthz` probes, Cloud Monitoring SLIs/SLOs with error budgets, OpenTelemetry Cloud Trace, structured JSON Cloud Logging (`dispatch_proposed`, `dispatch_deduplicated`, `saif_pij_blocked`), Terraform Infrastructure Manager IaC, and Cloud Build canary/automated rollback.

### 5.2 CI/CD & Continuous Evaluation
- `cloudbuild.yaml` updated with `_SERVICE_NAME: "svc-demo05-googlews"` and runs full regression suite (v1 + v2 Unit Tests, Hypothesis PBT, DLP-safe AI Evals, SAST, CVE scan, Zero-Trust deploy, smoke test, Speed-1 Spanner Graph Sync).

---

## 6. Performance Optimization, FinOps & Sustainability (`WAF-04`, `WAF-05`, `WAF-06`)

- O(1) dictionary lookup for `X-Idempotency-Key` (`<5ms`), single-region `asia-southeast1` Cloud Run with non-prod scale-to-zero (`min-instances=0`), and lightweight `gemini-4-hydrogen` (`location=global`).

---

## 7. Architectural Decision Records (ADRs)

| ADR ID | Competing WAF Pillars | Architectural Tension | Selected Resolution & Justification |
| :--- | :--- | :--- | :--- |
| **ADR-239633 (ETH-004)** | Reliability & Safety (`WAF-03`, `SAIF-RAC`) vs. Simplicity | Preventing duplicate shift-handover submissions and unsafe infeasible proposals without heavy external DB in workshop `nonprod`. | Enforce mandatory `X-Idempotency-Key` + deterministic feasibility/escalation rules in a thread-safe ledger (`app/dispatch_audit.py`) with clean repository interface for `prod` Cloud SQL/Spanner persistence. |

---

## 8. Failure Mode & Effects Analysis (FMEA)

| ID | Component | Failure Mode | Blast Radius | Detection Signal | Automated Mitigation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FMEA-V2-01** | `/v1/dispatch/propose` | Network retry sends duplicate POST | Double-counted audit savings | `deduplicated: true` log event | Return original `proposal_id` via `X-Idempotency-Key` without incrementing totals |
| **FMEA-V2-02** | `/v1/dispatch/propose` | Operator submits infeasible MILP result | Unsafe plant dispatch proposal | HTTP 400 validation event | Deterministic guard rejects `feasible == False` with HTTP 400 |
| **FMEA-V2-03** | `/v1/dispatch/propose` | Prompt injection or raw PII in `operator_note` | Log leakage / indirect PIJ | `SAIF_PIJ_BLOCKED` / redaction count | Block PIJ (`400`) and tokenize PII (`[REDACTED_*]`) before storage |

---

## 9. Step-by-Step Implementation Plan & Test Design

### Step 1: Idempotent Dispatch Proposal & Audit Engine (`app/models.py`, `app/dispatch_audit.py`, `app/main.py`)
- **Implementation:** Add Pydantic models (`DispatchProposalRequest`, `DispatchProposalResponse`, `DispatchAuditSummary`), thread-safe `DispatchAuditStore`, and FastAPI routes `POST /v1/dispatch/propose` + `GET /v1/dispatch/audit` without breaking any v1 endpoints.
- **Unit Tests (`tests/test_dispatch_audit.py`):** Verify missing `X-Idempotency-Key` (`400`), infeasible rejection (`400`), `STANDARD` vs `SUPERVISOR_ESCALATION` tiering, exact deduplication on retry, PII redaction & PIJ rejection in `operator_note`, and `/v1/dispatch/audit` totals.
- **Property-Based Tests (`tests/test_pbt_invariants.py`):** Hypothesis PBT verifying that submitting the same `X-Idempotency-Key` $N \in [2..8]$ times ALWAYS produces exactly 1 recorded proposal, identical `proposal_id`, and `deduplicated_replays == N - 1`.

### Step 2: Interactive Animated SVG Process Diagram & Dispatch UI (`app/static/index.html`, `cloudbuild.yaml`)
- **Implementation:** Add the animated SVG process diagram (OLE1, OLE4, OLE2, OLE3 columns, tanks with Min/Max/Projected markers, animated pipes, Actual vs. Optimal toggle) and Dispatch Proposal / Audit UI panel to `app/static/index.html`, and align `cloudbuild.yaml` default `_SERVICE_NAME` to `svc-demo05-googlews`.
- **Verification:** Full v1 + v2 regression (`ruff`, `mypy`, `pytest` Unit + Hypothesis PBT, `evals/run_eval.py` with v2 audit eval case).

---

## 10. Plan Progress Tracking & Living Spec Synchronization
- **Progress Report:** Updated in `specs/plan/PROGRESS_REPORT_20261218.md`.
- **Living Spec Sync:** Synced to Cloud Spanner via Speed-1 `POST /v1/specs/sync` upon `main` merge so `ethylene-dispatch-propose-v2` and `ethylene-dispatch-audit-v2` appear in live Spanner topology.
