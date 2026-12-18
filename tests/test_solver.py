"""Unit tests for Ethylene Network Optimizer MILP solver, feed modes, and RUN/SD rules."""

from __future__ import annotations

import pytest

from app.data_store import DATA_STORE, classify_feed_mode
from app.models import BU_KEYS, RD_KEYS, OptimizeRequest
from app.solver import run_optimization


def test_classify_feed_mode_rules() -> None:
    assert classify_feed_mode(35.0, 10.0, 0.0) == "Ethane"
    assert classify_feed_mode(10.0, 85.0, 0.0) == "Propane"
    assert classify_feed_mode(30.0, 45.0, 0.0) == "Mixed"
    assert classify_feed_mode(None, 45.0, 0.0) == "No data"


def test_ole1_sd_auto_detected_and_forces_zero_rd() -> None:
    res = run_optimization(OptimizeRequest(date="2025-01-01", days=3), DATA_STORE)
    assert res.run_states["RD1"] == "SD"
    assert res.run_states["RD3"] == "RUN"
    assert any("RD1" in w for w in res.warnings)


def test_propane_mode_auto_detected_on_april_date() -> None:
    res = run_optimization(OptimizeRequest(date="2025-04-06", days=3), DATA_STORE)
    assert res.mode_used == "Propane"
    assert res.unit_costs_thb_t["RD22"] == 654.0


def test_feasible_optimization_respects_mass_balance_and_tanks() -> None:
    res = run_optimization(OptimizeRequest(date="2026-11-23", days=3), DATA_STORE)
    assert res.feasible is True
    assert res.optimal_flows is not None
    assert res.optimal_cost_thb_day is not None
    assert res.benefit_thb_day is not None

    opt_net = sum(res.optimal_flows[k] for k in BU_KEYS) - sum(res.optimal_flows[k] for k in RD_KEYS)
    assert opt_net == pytest.approx(res.network_balance_th, abs=1e-3)
    for tp in res.tank_projections:
        assert tp.optimal_end_t is not None
        assert tp.min_t - 0.5 <= tp.optimal_end_t <= tp.max_t + 0.5


def test_infeasible_scenario_returns_diagnostic_note() -> None:
    res = run_optimization(
        OptimizeRequest(
            date="2026-11-23",
            days=3,
            inv_bounds={
                "OLE1": (4900.0, 4950.0),
                "OLE2": (7900.0, 7950.0),
                "OLE3": (9900.0, 9950.0),
                "OLE4": (5900.0, 5950.0),
            },
        ),
        DATA_STORE,
    )
    assert res.feasible is False
    assert res.status == "INFEASIBLE"
    assert res.infeasibility_note is not None
    assert "No feasible solution" in res.infeasibility_note
