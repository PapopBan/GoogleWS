"""Pydantic domain models and API contracts for Ethylene Network Optimizer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

FeedMode = Literal["Ethane", "Propane", "Mixed"]
ModeSource = Literal["Auto", "Manual"]
PlantRunStatus = Literal["RUN", "SD"]

RD_KEYS: tuple[str, ...] = ("RD1", "RD21", "RD22", "RD3", "RD4")
BU_KEYS: tuple[str, ...] = ("BU1", "BU2", "BU3", "BU4")
TANK_KEYS: tuple[str, ...] = ("OLE1", "OLE2", "OLE3", "OLE4")

TANKS: dict[str, dict[str, object]] = {
    "OLE1": {"rd": ("RD1",), "bu": "BU1"},
    "OLE2": {"rd": ("RD21", "RD22"), "bu": "BU2"},
    "OLE3": {"rd": ("RD3",), "bu": "BU3"},
    "OLE4": {"rd": ("RD4",), "bu": "BU4"},
}

PLANT_OF: dict[str, str] = {
    "RD1": "OLE1",
    "RD21": "OLE2/1",
    "RD22": "OLE2/2",
    "RD3": "OLE3",
    "RD4": "OLE4",
    "BU1": "OLE1",
    "BU2": "OLE2",
    "BU3": "OLE3",
    "BU4": "OLE4",
}


class ModeCostEntry(BaseModel):
    RD22: float = Field(..., ge=0)
    BU2: float = Field(..., ge=0)


def _default_mode_cost() -> dict[FeedMode, ModeCostEntry]:
    return {
        "Ethane": ModeCostEntry(RD22=918.0, BU2=264.0),
        "Propane": ModeCostEntry(RD22=654.0, BU2=264.0),
        "Mixed": ModeCostEntry(RD22=1275.0, BU2=264.0),
    }


class DefaultConfig(BaseModel):
    days: int = Field(default=3, ge=1, le=60)
    mode_source: ModeSource = "Auto"
    mode: FeedMode = "Ethane"
    sd_threshold: float = Field(default=10.0, ge=0)
    cost: dict[str, float] = Field(
        default_factory=lambda: {
            "RD1": 1762.0,
            "RD21": 1132.0,
            "RD3": 711.0,
            "RD4": 555.0,
            "BU1": 351.0,
            "BU3": 400.0,
            "BU4": 425.0,
        }
    )
    mode_cost: dict[FeedMode, ModeCostEntry] = Field(default_factory=_default_mode_cost)
    rd_bounds: dict[str, tuple[float, float]] = Field(
        default_factory=lambda: {
            "RD1": (1.73, 5.1),
            "RD21": (3.0, 15.0),
            "RD22": (2.8, 22.0),
            "RD3": (2.0, 25.0),
            "RD4": (2.0, 20.0),
        }
    )
    bu_bounds: dict[str, tuple[float, float]] = Field(
        default_factory=lambda: {
            "BU1": (8.0, 39.8),
            "BU3": (20.0, 65.0),
            "BU4": (15.0, 39.5),
        }
    )
    bu2_zone1: tuple[float, float] = (2.8, 5.0)
    bu2_zone2: tuple[float, float] = (15.0, 49.5)
    inv_bounds: dict[str, tuple[float, float]] = Field(
        default_factory=lambda: {
            "OLE1": (2000.0, 5000.0),
            "OLE2": (2000.0, 8000.0),
            "OLE3": (4100.0, 10000.0),
            "OLE4": (2000.0, 6000.0),
        }
    )


class OptimizeRequest(BaseModel):
    date: str | None = Field(default=None, max_length=20)
    days: int = Field(default=3, ge=1, le=60)
    mode_source: ModeSource = "Auto"
    mode: FeedMode = "Ethane"
    sd_threshold: float = Field(default=10.0, ge=0)
    run_overrides: dict[str, PlantRunStatus] = Field(default_factory=dict)
    actual_flows: dict[str, float] | None = None
    inventories: dict[str, float] | None = None
    cost: dict[str, float] | None = None
    mode_cost: dict[FeedMode, ModeCostEntry] | None = None
    rd_bounds: dict[str, tuple[float, float]] | None = None
    bu_bounds: dict[str, tuple[float, float]] | None = None
    bu2_zone1: tuple[float, float] | None = None
    bu2_zone2: tuple[float, float] | None = None
    inv_bounds: dict[str, tuple[float, float]] | None = None


class TankProjection(BaseModel):
    tank: str
    current_t: float
    min_t: float
    max_t: float
    actual_end_t: float
    optimal_end_t: float | None = None
    daily_optimal_t: list[float] = Field(default_factory=list)


class OptimizeResponse(BaseModel):
    date: str | None = None
    feasible: bool
    status: Literal["OPTIMAL", "INFEASIBLE"]
    days: int
    hours: int
    network_balance_th: float
    mode_used: FeedMode
    mode_source_label: str
    run_states: dict[str, PlantRunStatus]
    actual_flows: dict[str, float]
    optimal_flows: dict[str, float] | None = None
    bu_states: dict[str, str] = Field(default_factory=dict)
    unit_costs_thb_t: dict[str, float]
    actual_cost_thb_day: float
    optimal_cost_thb_day: float | None = None
    benefit_thb_day: float | None = None
    saving_pct: float | None = None
    tank_projections: list[TankProjection] = Field(default_factory=list)
    infeasibility_note: str | None = None
    warnings: list[str] = Field(default_factory=list)


class BacktestRequest(BaseModel):
    start_date: str | None = None
    end_date: str | None = None
    days: int = Field(default=3, ge=1, le=60)
    mode_source: ModeSource = "Auto"
    mode: FeedMode = "Ethane"
    sd_threshold: float = Field(default=10.0, ge=0)


class BacktestDaySummary(BaseModel):
    date: str
    feasible: bool
    mode_used: FeedMode
    actual_cost_thb_day: float | None = None
    optimal_cost_thb_day: float | None = None
    benefit_thb_day: float | None = None
    saving_pct: float | None = None
    sd_plants: list[str] = Field(default_factory=list)


class BacktestResponse(BaseModel):
    total_days: int
    feasible_days: int
    infeasible_days: int
    total_benefit_thb: float
    avg_benefit_thb_day: float
    daily_results: list[BacktestDaySummary]


class CopilotExplainRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1500)
    optimization_result: OptimizeResponse
    scenario_note: str | None = Field(default=None, max_length=500)


class CopilotExplainResponse(BaseModel):
    request_id: str
    summary: str
    key_drivers: list[str]
    recommendations: list[str]
    redaction_counts: dict[str, int]
    degraded_mode: bool = False
    as_of_timestamp: str


EscalationTier = Literal["STANDARD", "SUPERVISOR_ESCALATION"]


class DispatchProposalRequest(BaseModel):
    optimization_result: OptimizeResponse
    operator_note: str = Field(default="", max_length=500)


class DispatchProposalResponse(BaseModel):
    proposal_id: str
    idempotency_key: str
    deduplicated: bool
    escalation_tier: EscalationTier
    escalation_reasons: list[str] = Field(default_factory=list)
    date: str | None = None
    mode_used: FeedMode
    benefit_thb_day: float
    sanitized_note: str
    redaction_counts: dict[str, int] = Field(default_factory=dict)
    created_at: str


class DispatchAuditSummary(BaseModel):
    total_proposals: int
    deduplicated_replays: int
    supervisor_escalations: int
    total_projected_benefit_thb_day: float
    proposals: list[DispatchProposalResponse] = Field(default_factory=list)
