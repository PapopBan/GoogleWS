# Architecture Design: Ethylene Network Optimizer (`svc-demo05-runbook-ai`)

- **Application:** Ethylene Network Optimizer (OLE R/D & B/U Minimum-Cost Dispatch + AI Operations Copilot)
- **Service Name:** `svc-demo05-googlews`
- **Repository:** `PapopBan/GoogleWS`
- **GCP Project / Region:** `ai-sdlc-demo-517710` / `asia-southeast1` (Cloud Run) + `global` (Vertex AI `gemini-4-hydrogen`)
- **Workload Type:** `hybrid` (Modern Web UI + Animated SVG Process Diagram + Deterministic FastAPI MILP Solver + Idempotent Dispatch Audit + Server-Side Excel/PI Pipeline + Gemini 4 Hydrogen AI Copilot)
- **Environment / Profile:** `nonprod` / `standard`
- **Interactive Diagram Asset:** [`ethylene-optimizer-architecture.html`](./ethylene-optimizer-architecture.html)
- **WAF & SAIF Compliance Review:** [`waf-saif-review_ethylene-optimizer.md`](./waf-saif-review_ethylene-optimizer.md)
- **Governing Policy Source:** Live Cloud Spanner `SdlcGraph` (`WAF-01`..`WAF-06`, `SAIF-PIJ`, `SAIF-EDH`, `SAIF-RAC`, `SAIF-MST`, `SAIF-DMS`, `GOV-R13`)

---

## 1. Prototype Exploration Summary (As-Is HTML vs. Target Cloud Application)

| Dimension | As-Is Uploaded HTML Prototype | Target Cloud Run Hybrid AI App (`svc-demo05-runbook-ai`) |
| :--- | :--- | :--- |
| **Security & Auth** | Standalone local HTML file; zero authentication or audit trail. | **Pattern 1B Zero-Trust Cloud Run** (`--no-allow-unauthenticated`, OIDC/IAP JWT verification, zero public IAM bindings). |
| **Optimization Engine** | Browser-only JS dense two-phase Simplex enumerating 24 binary/zone combinations (`RD1, RD21, RD22, RD3, RD4`, `BU1..BU4`). | **Deterministic Python MILP/LP Solver API (`POST /v1/optimize`)** with exact 24-combination MILP verification, **Multi-Day Backtest (`POST /v1/backtest`)**, and **What-If Scenario Compare**. |
| **Data & Excel I/O** | 692 daily rows hardcoded in HTML `<script>` + external CDN `cdnjs.cloudflare.com/.../xlsx.full.min.js` (supply-chain & offline risk). | **Server-side Excel (`openpyxl`) import/export** (`POST /v1/data/upload`, `GET /v1/data/template`, `GET /v1/data/export`) + built-in historical dataset — **zero external CDN dependencies**. |
| **Domain Logic** | OLE2/2 Feed Mode auto-detection (`Ethane` / `Propane` / `Mixed` / fallback per `Monitor!AL41`) & Plant `RUN`/`SD` threshold (`< 10 T/H`). | Preserved 100% faithfully in tested, type-safe Python domain services with Hypothesis Property-Based Tests verifying mass balance ($\sum \text{BU} - \sum \text{RD} = N$) and tank horizon bounds. |
| **Decision Explainability** | One-line raw infeasibility text; no guidance on why dispatch shifted or how to resolve bottlenecks. | **Gemini 2.5 Flash AI Operations Copilot (`POST /v1/copilot/explain`)** behind **4-point SAIF guardrails** (DLP redaction + Direct/Indirect PIJ defense + Output scrub) explaining savings drivers, diagnosing infeasible tank/bound bottlenecks, and suggesting What-If adjustments strictly grounded in solver output. |

---

## 2. System Topology (Pattern 1B Zero-Trust Hybrid AI)

```mermaid
flowchart LR
    Op([Plant Engineer / Operator]) -->|1. Google OIDC / IAP Token| Edge["Cloud Run Pattern 1B<br/>(--no-allow-unauthenticated + JWT Verify)"]
    Edge -->|2. Interactive Dashboard & API| UI["Modern Web UI + FastAPI Runtime<br/>(svc-demo05-runbook-ai, asia-southeast1)"]
    UI -->|3. Deterministic Solve / Backtest| Solver["MILP Dispatch Engine<br/>(24-State LP + Feed Mode + RUN/SD)"]
    UI -->|4. Server-Side Excel I/O| Excel["openpyxl Parser & Exporter<br/>(Zero External CDN)"]
    UI -->|5. Scenario & Historical Store| Store["Versioned PI Dataset & Scenario Store<br/>(In-Memory / SQLite)"]
    UI -->|6. before_agent / before_model| InGuard["4-Point SAIF Guardrails<br/>(DLP Redaction + Direct/Indirect PIJ)"]
    InGuard -->|7. Grounded Solver Context| LLM["Vertex AI Gemini 2.5 Flash<br/>(asia-southeast1, Pinned Model, Budgets)"]
    LLM -->|8. after_model Scrub + Validate| OutGuard["Output DLP + URL Exfil Filter"]
    OutGuard -->|9. Grounded Explanation| UI
    UI -->|10. Structured OTel Telemetry| Ops["Cloud Logging + Cloud Trace + SLOs"]
```

---

## 3. Target API Contract Surface (v1)

| Method | Path | Purpose | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Serve modern interactive Ethylene Network Optimizer Dashboard (Board, Animated SVG Process Diagram, Scenario Compare, AI Copilot Drawer) | OIDC / IAP |
| `GET` | `/health` | External authenticated health check (Cloud Build smoke probe) | OIDC / IAP |
| `GET` | `/healthz` | Internal Cloud Run liveness/startup probe | Internal |
| `GET` | `/v1/data/dates` | List available historical dates with auto-detected OLE2/2 feed mode & RUN/SD status | OIDC / IAP |
| `POST` | `/v1/optimize` | Run deterministic minimum-cost MILP dispatch for a scenario (single date + overrides + costs/bounds + horizon) | OIDC / IAP |
| `POST` | `/v1/backtest` | Run multi-day batch optimization across a date range and return aggregate THB savings & feasibility summary | OIDC / IAP |
| `POST` | `/v1/data/upload` | Server-side Excel (`.xlsx`) upload & PI header validation (`Plant / Description / PI tag`) | OIDC / IAP |
| `GET` | `/v1/data/template` | Download server-generated `.xlsx` input template with Instructions sheet | OIDC / IAP |
| `POST` | `/v1/copilot/explain` | SAIF-guarded Gemini 4 Hydrogen (`location=global`, `max_output_tokens=4096`) explanation of optimal dispatch savings, infeasibility root cause, and What-If recommendations | OIDC / IAP |
| `POST` | `/v1/dispatch/propose` | **(v2)** Submit an operator-approved optimal dispatch proposal with mandatory `X-Idempotency-Key` duplicate-request protection, deterministic feasibility/safety-cap validation, and escalation tier (`STANDARD` / `SUPERVISOR_ESCALATION`) | OIDC / IAP |
| `GET` | `/v1/dispatch/audit` | **(v2)** Return structured audit summary of submitted dispatch proposals, deduplicated counts, and total projected THB/day savings | OIDC / IAP |
