"""FastAPI application for Ethylene Network Optimizer (svc-demo05-runbook-ai)."""

from __future__ import annotations

import json
import logging
import os
import pathlib
import time
from typing import Annotated, Any

from fastapi import FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response

from app.copilot import UpstreamDegradedError, explain_optimization
from app.data_store import DATA_STORE
from app.dispatch_audit import DISPATCH_AUDIT_STORE
from app.excel_io import export_excel_bytes, parse_excel_bytes
from app.guardrails import PromptInjectionBlockedError
from app.models import (
    RD_KEYS,
    BacktestDaySummary,
    BacktestRequest,
    BacktestResponse,
    CopilotExplainRequest,
    CopilotExplainResponse,
    DefaultConfig,
    DispatchAuditSummary,
    DispatchProposalRequest,
    DispatchProposalResponse,
    FeedMode,
    ModeSource,
    OptimizeRequest,
    OptimizeResponse,
)
from app.solver import run_optimization

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(message)s")
logger = logging.getLogger("ethylene_optimizer")

STATIC_DIR = pathlib.Path(__file__).resolve().parent / "static"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

app = FastAPI(
    title="Ethylene Network Optimizer",
    version="1.0.0",
    description="Zero-Trust Cloud Run Hybrid AI Optimizer for OLE R/D & B/U Minimum-Cost Dispatch",
)


def _log_event(event: str, **fields: Any) -> None:
    logger.info(json.dumps({"event": event, **fields}, default=str))


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    """External authenticated health check (Cloud Build smoke probe)."""
    return {
        "status": "ok",
        "service": os.getenv("SERVICE_NAME", "svc-demo05-googlews"),
        "version": "2.0.0",
    }


@app.get("/healthz")
def healthz() -> dict[str, str]:
    """Container-local Cloud Run liveness & startup probe."""
    return {"status": "alive"}


@app.get("/v1/config/defaults")
def get_defaults() -> DefaultConfig:
    return DefaultConfig()


@app.get("/v1/data/dates")
def list_dates(
    mode_source: ModeSource = "Auto",
    fallback_mode: FeedMode = "Ethane",
    sd_threshold: float = 10.0,
) -> dict[str, Any]:
    mode_tbl = DATA_STORE.build_mode_table(mode_source, fallback_mode)
    items = []
    for entry in mode_tbl:
        d = entry["date"]
        run_states = DATA_STORE.run_states_for(d, sd_threshold)
        items.append(
            {
                "date": d,
                "mode_used": entry["used"],
                "mode_source": entry["src"],
                "feed_eth": entry["eth"],
                "feed_pro": entry["pro"],
                "feed_lpg": entry["lpg"],
                "run_states": run_states,
            }
        )
    return {"file": DATA_STORE.file_name, "count": len(items), "dates": items}


@app.post("/v1/optimize", response_model=OptimizeResponse)
def optimize_scenario(req: OptimizeRequest, request: Request) -> OptimizeResponse:
    t0 = time.perf_counter()
    try:
        res = run_optimization(req, DATA_STORE)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    _log_event(
        "optimize_complete",
        date=res.date,
        feasible=res.feasible,
        mode=res.mode_used,
        benefit_thb_day=res.benefit_thb_day,
        latency_ms=latency_ms,
        caller_present=bool(request.headers.get("x-goog-authenticated-user-email")),
    )
    return res


@app.post("/v1/backtest", response_model=BacktestResponse)
def run_backtest(req: BacktestRequest) -> BacktestResponse:
    dates = DATA_STORE.dates
    if req.start_date:
        dates = [d for d in dates if d >= req.start_date]
    if req.end_date:
        dates = [d for d in dates if d <= req.end_date]
    if len(dates) > 120:
        raise HTTPException(status_code=400, detail="Backtest range capped at 120 days (SAIF-DMS).")

    summaries: list[BacktestDaySummary] = []
    feasible_days = 0
    total_benefit = 0.0
    for d in dates:
        try:
            res = run_optimization(
                OptimizeRequest(
                    date=d,
                    days=req.days,
                    mode_source=req.mode_source,
                    mode=req.mode,
                    sd_threshold=req.sd_threshold,
                ),
                DATA_STORE,
            )
            if res.feasible and res.benefit_thb_day is not None:
                feasible_days += 1
                total_benefit += res.benefit_thb_day
            summaries.append(
                BacktestDaySummary(
                    date=d,
                    feasible=res.feasible,
                    mode_used=res.mode_used,
                    actual_cost_thb_day=res.actual_cost_thb_day,
                    optimal_cost_thb_day=res.optimal_cost_thb_day,
                    benefit_thb_day=res.benefit_thb_day,
                    saving_pct=res.saving_pct,
                    sd_plants=[k for k in RD_KEYS if res.run_states[k] == "SD"],
                )
            )
        except ValueError:
            summaries.append(BacktestDaySummary(date=d, feasible=False, mode_used=req.mode))

    avg_ben = (total_benefit / feasible_days) if feasible_days > 0 else 0.0
    return BacktestResponse(
        total_days=len(summaries),
        feasible_days=feasible_days,
        infeasible_days=len(summaries) - feasible_days,
        total_benefit_thb=round(total_benefit, 2),
        avg_benefit_thb_day=round(avg_ben, 2),
        daily_results=summaries,
    )


@app.post("/v1/data/upload")
async def upload_excel(file: Annotated[UploadFile, File(...)]) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xlsm")):
        raise HTTPException(status_code=400, detail="Only .xlsx / .xlsm workbooks are supported.")
    payload = await file.read()
    if len(payload) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Upload exceeds 5 MB limit (SAIF-DMS).")
    try:
        parsed = parse_excel_bytes(payload, file.filename)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid Excel workbook: {exc}") from exc
    DATA_STORE.load_dataset(parsed["file"], parsed["dates"], parsed["cols"])
    _log_event("excel_uploaded", file=parsed["file"], days=len(parsed["dates"]))
    return {"status": "ok", "file": parsed["file"], "days_loaded": len(parsed["dates"]), "dates": parsed["dates"]}


@app.get("/v1/data/template")
def download_template(all_dates: bool = False) -> Response:
    target_dates = DATA_STORE.dates if all_dates else ([DATA_STORE.dates[-1]] if DATA_STORE.dates else [])
    data = export_excel_bytes(DATA_STORE, target_dates)
    fname = "Ethylene_optimizer_all_data.xlsx" if all_dates else "Ethylene_optimizer_input_template.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/v1/copilot/explain", response_model=CopilotExplainResponse)
def copilot_explain(req: CopilotExplainRequest) -> CopilotExplainResponse | JSONResponse:
    try:
        return explain_optimization(req)
    except PromptInjectionBlockedError as exc:
        _log_event("saif_pij_blocked", stage=exc.stage)
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": str(exc)}) from exc
    except UpstreamDegradedError as exc:
        _log_event("copilot_degraded", as_of_timestamp=exc.as_of_timestamp)
        return JSONResponse(
            status_code=503,
            content={
                "status": "UPSTREAM_UNAVAILABLE_DEGRADED",
                "message": str(exc),
                "is_cached_degraded": False,
                "as_of_timestamp": exc.as_of_timestamp,
            },
        )


@app.post("/v1/dispatch/propose", response_model=DispatchProposalResponse)
def propose_dispatch(
    req: DispatchProposalRequest,
    x_idempotency_key: Annotated[str | None, Header(alias="X-Idempotency-Key")] = None,
) -> DispatchProposalResponse:
    if not x_idempotency_key:
        raise HTTPException(status_code=400, detail="Missing required header 'X-Idempotency-Key'.")
    try:
        res = DISPATCH_AUDIT_STORE.propose(req, x_idempotency_key)
    except PromptInjectionBlockedError as exc:
        _log_event("saif_pij_blocked", stage=exc.stage)
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _log_event(
        "dispatch_proposed",
        proposal_id=res.proposal_id,
        deduplicated=res.deduplicated,
        escalation_tier=res.escalation_tier,
        benefit_thb_day=res.benefit_thb_day,
    )
    return res


@app.get("/v1/dispatch/audit", response_model=DispatchAuditSummary)
def get_dispatch_audit() -> DispatchAuditSummary:
    return DISPATCH_AUDIT_STORE.summary()
