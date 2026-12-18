# Google Cloud WAF & SAIF 2.0 Compliance Review: Ethylene Network Optimizer (`svc-demo05-runbook-ai`)

- **Application:** Ethylene Network Optimizer (OLE R/D & B/U Minimum-Cost Dispatch + Gemini AI Copilot)
- **Service:** `svc-demo05-googlews` (`PapopBan/GoogleWS`)
- **Workload Type:** `hybrid` (Modern Web UI + Animated SVG Process Diagram + Deterministic Python MILP Solver + Idempotent Dispatch Proposal/Audit + Server-Side Excel I/O + Vertex AI Gemini 4 Hydrogen Copilot)
- **Target Project / Region:** `ai-sdlc-demo-517710` / `asia-southeast1` (Cloud Run) + `global` (Vertex AI `gemini-4-hydrogen`) (`nonprod` / `standard`)
- **Policy Source:** Live Cloud Spanner `SdlcGraph` (`query_governing_policies`, 12 baseline policies)

---

## 1. Google Cloud Well-Architected Framework (WAF — 6 Pillars)

| Pillar | Policy ID | Architectural Control for `svc-demo05-runbook-ai` |
| :--- | :--- | :--- |
| **1. Operational Excellence** | `WAF-01` | Terraform Infrastructure Manager IaC, Cloud Build CI/CD (`cloudbuild.yaml`, `requestedVerifyOption: VERIFIED`, `logging: CLOUD_LOGGING_ONLY`) with canary/automated rollback on smoke-test failure, dual `/health` + `/healthz` probes, structured JSON Cloud Logging + OpenTelemetry Cloud Trace, and Cloud Monitoring SLIs/SLOs with error budgets and burn-rate alerts. |
| **2. Security, Privacy & Compliance** | `WAF-02` | **Pattern 1B Zero-Trust Cloud Run** (`--no-allow-unauthenticated`, zero public IAM, Direct Cloud Run IAP + `x-goog-iap-jwt-assertion` JWT verification), removal of untrusted external `cdnjs` XLSX script (server-side `openpyxl`), shift-left CodeMender SAST (`ruff --select S`), Artifact Analysis CVE scan, SHA-256 digest-pinned images, SLSA Level 3 + Binary Authorization, Cloud DLP PII/secret redaction, and documented VPC-SC + Cloud KMS (`CMEK`) perimeter upgrade path for `prod`. |
| **3. Reliability** | `WAF-03`, `GOV-R13` | Pragmatic `99.5%` non-prod SLO (`99.9%` prod target), RTO 15m / RPO 0 (stateless MILP solver + versioned PI dataset), bounded timeouts + retries with exponential backoff + jitter on Vertex AI calls, and **WAF Graceful Degradation**: deterministic MILP optimization (`POST /v1/optimize`) continues working 100% independently even if Gemini is degraded; `/v1/copilot/explain` returns explicit `503 UPSTREAM_UNAVAILABLE_DEGRADED` with `as_of_timestamp` (zero synthetic fake AI answers). |
| **4. Cost Optimization** | `WAF-04` | Non-prod scale-to-zero (`min-instances=0`), Gemini 2.5 Flash model routing for low cost per copilot explanation, mandatory GCP labels (`env=nonprod`, `service=svc-demo05-runbook-ai`, `owner=demo05`), and hard token/step ceilings. |
| **5. Performance Optimization** | `WAF-05` | Single-region co-location (`asia-southeast1`) for Cloud Run and Vertex AI, `<100ms` deterministic 24-state MILP solve latency, `<2.5s` p95 AI copilot explanation latency, and Startup CPU Boost. |
| **6. Sustainability** | `WAF-06` | `asia-southeast1` regional co-location, smallest viable model (`gemini-2.5-flash`), scale-to-zero idle compute, and 90-day log retention TTL. |

### Cross-Pillar Trade-Off & ADR Summary
- **ADR-ETH-001 (Pattern 1B Direct Cloud Run IAM/IAP vs. Pattern 1A ALB + Cloud Armor):** Selected **Pattern 1B** for `nonprod` internal workshop to preserve `$0` idle baseline (`WAF-04`) while enforcing strict Zero-Trust (`WAF-02`). Production plant cutover promotes to Pattern 1A + VPC-SC + CMEK.
- **ADR-ETH-002 (Deterministic MILP Solver Separated from Probabilistic AI Copilot):** All mathematical dispatch calculations (`RD1..RD4`, `BU1..BU4`, mass balance, tank projections, THB/day cost) run strictly in deterministic Python code — Gemini 2.5 Flash is read-only and explains/diagnoses verified solver JSON output behind 4-point SAIF guardrails so the LLM can never alter or hallucinate plant setpoints.
- **ADR-ETH-004 (v2 Idempotent Dispatch Proposal & Escalation Boundary):** `POST /v1/dispatch/propose` enforces mandatory `X-Idempotency-Key` deduplication, rejects infeasible or out-of-bounds proposals deterministically, flags high-delta dispatches (`> 250,000 THB/day` or any `SD` plant) as `SUPERVISOR_ESCALATION`, and records sanitized audit events (`GET /v1/dispatch/audit`) with zero autonomous DCS writes (`SAIF-RAC`).

---

## 2. Google Secure AI Framework (SAIF & SAIF 2.0) Compliance Matrix

### 2.1 The 6 SAIF Core Elements
1. **Expand security foundations:** Zero-Trust Cloud Run IAM/IAP, non-root container, SLSA L3 digest-pinned builds, zero external CDN JS.
2. **Extend detection & response:** Structured JSON telemetry of solver status, Excel upload validation, guardrail verdicts, and redaction counts (zero raw PII/secrets in logs).
3. **Automate defenses:** 4-point inline Model Armor + Cloud DLP redaction callbacks, pre-build SAST, and automated DLP-safe AI evals in CI/CD.
4. **Harmonize platform controls:** Governed via Cloud Spanner `SdlcGraph`, Unified MCP Gateway, and canonical `cloudbuild.yaml`.
5. **Adapt controls:** Golden eval dataset (dispatch explanations, infeasibility diagnostics, red-team PIJ prompts) + Rule 13 4-Step RCA regression loop.
6. **Contextualize business risks:** Strictly advisory read-only AI Copilot — zero autonomous DCS/PLC write actions; operators retain full human control over plant setpoints (`SAIF-RAC`).

### 2.2 Complete 15 Standardized SAIF Risks (`DP`..`RAC`)
| Layer | Risk IDs | Mitigation in `svc-demo05-runbook-ai` |
| :--- | :--- | :--- |
| **Data** | `DP`, `UTD`, `EDH` | Strict server-side Excel schema validation (bounds/type checks); zero customer/plant data used for model training; bidirectional Cloud DLP / deterministic redaction strips operator emails, credentials, and PII before LLM/logging (`SAIF-EDH`). |
| **Infrastructure** | `MST`, `MXF`, `MDT`, `DMS` | Zero external CDN scripts, SHA-256 digest-pinned containers, Artifact Analysis CVE scan, SLSA L3 (`SAIF-MST`); hard request size caps, upload size limits, `AGENT_MAX_STEPS`, and token/timeout budgets (`SAIF-DMS`). |
| **Model** | `MRE`, `IIC`, `PIJ`, `MEV`, `SDD`, `ISD` | **4-Point Inline Model Armor + Cloud DLP Guardrails:** `before_agent_callback` / `before_model_callback` (direct prompt injection block + Cloud DLP PII tokenization), `after_tool_callback` (indirect PIJ scan on uploaded Excel notes/scenario names), and `after_model_callback` (output DLP scrubbing + Markdown/URL allowlist) (`SAIF-PIJ`); pinned `gemini-2.5-flash` model. |
| **Application & Agent** | `IMO`, `RAC` | **SAIF 2.0 Agentic Controls:** End-user identity propagation (`User Auth` / OIDC `@caller_email`), strict read-only advisory AI boundary (zero DCS/PLC mutations; deterministic solver owns all numeric setpoints), output URL/Markdown image exfiltration scrubbing, execution budgets, and externalized cryptographic HITL approval gates (`GATE_1`..`GATE_3`) (`SAIF-RAC`). |
