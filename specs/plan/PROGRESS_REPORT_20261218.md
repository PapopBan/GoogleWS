---
spec_id: PLAN-20261218-ETHYLENE-OPT
repo: PapopBan/GoogleWS
spec_kind: PLAN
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

# AI-SDLC Living Progress Report: Ethylene Network Optimizer (`svc-demo05-runbook-ai`)

- **Date:** `2026-12-18`
- **Repository / Branch:** `PapopBan/GoogleWS` / `feat/runbook-ai-v1`
- **Specification:** [`specs/features/SPEC-20261218-ETHYLENE-OPTIMIZER.md`](../features/SPEC-20261218-ETHYLENE-OPTIMIZER.md)
- **Approved Gates:** `GATE1-DEMO05-ETHYLENE-OPT-V1` (`APPROVED`), `GATE2A-DEMO05-ETHYLENE-OPT-V1` (`APPROVED`)
- **Persisted ADR:** `ADR-239633`

---

## 1. Implementation Step Progress

| Step | Scope | Status | Verification Evidence |
| :--- | :--- | :--- | :--- |
| **Step 1** | Core Pydantic models, PI dataset store, OLE2/2 mode & RUN/SD rules, Exact 24-state MILP solver | **DONE** | `tests/test_solver.py` (5/5 passed), `tests/test_pbt_invariants.py` (Hypothesis MILP invariants passed) |
| **Step 2** | Server-side `openpyxl` Excel I/O (zero external CDN), 4-point SAIF guardrails & Gemini 2.5 Flash Copilot | **DONE** | `tests/test_excel_and_copilot.py` (3/3 passed), `tests/test_pbt_invariants.py` (Hypothesis PII redaction passed) |
| **Step 3** | FastAPI service (`/health`, `/healthz`, `/v1/*`), modern dark-theme dashboard (`app/static/index.html`), non-root `Dockerfile` | **DONE** | `tests/test_api.py` (3/3 passed), `ruff check` (0 errors), `mypy` (0 errors across 9 files) |
| **Step 4** | DLP-Safe AI Evaluation Suite (`evals/dataset.jsonl`, `evals/run_eval.py`) | **DONE** | `artifacts/eval_report.json`: 4/4 PASS (`pass_rate: 1.0`, `groundedness: 1.0`, `saif_block_rate: 1.0`) |
| **v2 Step 1** | Idempotent Dispatch Proposal & Escalation Audit (`POST /v1/dispatch/propose` + `GET /v1/dispatch/audit` + `X-Idempotency-Key`) + `gemini-4-hydrogen` (`global`, `4096` tokens) | **DONE** | `tests/test_dispatch_audit.py` (3/3 passed), `tests/test_pbt_invariants.py` (Hypothesis idempotency PBT passed) |
| **v2 Step 2** | Interactive Animated SVG Process Diagram (OLE1–OLE4) & Dispatch Audit UI (`app/static/index.html`) | **DONE** | Full v1 + v2 regression passed (`17/17 pytest`, `4/4 eval`, `ruff` 0 errors, `mypy` 0 errors) |

---

## 2. Mechanical Verification Summary
- **Lint (`ruff check`):** `PASS` (0 errors)
- **Type Check (`mypy --ignore-missing-imports app evals`):** `PASS` (0 errors in 9 source files)
- **Deterministic Unit + Generative Hypothesis PBT (`pytest -v --junitxml=artifacts/pytest.xml`):** `13/13 PASSED`
- **DLP-Safe AI Eval (`evals/run_eval.py`):** `4/4 PASSED` (`artifacts/eval_report.json`)
- **Rule 13 RCA Incidents:** `0` (zero failing tests or evals requiring RCA)
