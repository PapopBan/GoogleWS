"""Exact two-phase Simplex LP & 24-combination MILP solver for Ethylene Network Optimizer."""

from __future__ import annotations

from typing import Any

from app.data_store import DATA_STORE, HistoricalDataStore
from app.models import (
    BU_KEYS,
    RD_KEYS,
    TANK_KEYS,
    TANKS,
    DefaultConfig,
    FeedMode,
    OptimizeRequest,
    OptimizeResponse,
    PlantRunStatus,
    TankProjection,
)

ALL_KEYS: tuple[str, ...] = (*RD_KEYS, *BU_KEYS)


def lp_solve(c: list[float], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Dense two-phase Simplex with Bland's rule: min c.x, x >= 0."""
    n = len(c)
    norm_rows: list[dict[str, Any]] = []
    for r in rows:
        a = list(r["a"])
        b = float(r["b"])
        op = str(r["op"])
        if b < 0.0:
            a = [-v for v in a]
            b = -b
            op = ">=" if op == "<=" else "<=" if op == ">=" else "="
        norm_rows.append({"a": a, "b": b, "op": op})

    m = len(norm_rows)
    n_s = sum(1 for r in norm_rows if r["op"] != "=")
    n_a = sum(1 for r in norm_rows if r["op"] != "<=")
    total_cols = n + n_s + n_a

    tableau: list[list[float]] = []
    basis: list[int] = []
    is_art = [False] * total_cols
    si = n
    ai = n + n_s

    for r in norm_rows:
        row = [0.0] * (total_cols + 1)
        for j in range(n):
            row[j] = float(r["a"][j])
        row[total_cols] = float(r["b"])
        if r["op"] == "<=":
            row[si] = 1.0
            basis.append(si)
            si += 1
        else:
            if r["op"] == ">=":
                row[si] = -1.0
                si += 1
            row[ai] = 1.0
            is_art[ai] = True
            basis.append(ai)
            ai += 1
        tableau.append(row)

    def pivot(piv_r: int, piv_c: int) -> None:
        pr = tableau[piv_r]
        pv = pr[piv_c]
        for j in range(total_cols + 1):
            pr[j] /= pv
        for i in range(m):
            if i == piv_r:
                continue
            factor = tableau[i][piv_c]
            if factor != 0.0:
                ti = tableau[i]
                for j in range(total_cols + 1):
                    ti[j] -= factor * pr[j]
        basis[piv_r] = piv_c

    def simplex(cost: list[float], allowed: list[bool]) -> str:
        for _ in range(20000):
            in_b = set(basis)
            enter = -1
            for j in range(total_cols):
                if not allowed[j] or j in in_b:
                    continue
                d = cost[j]
                for i in range(m):
                    d -= cost[basis[i]] * tableau[i][j]
                if d < -1e-9:
                    enter = j
                    break
            if enter < 0:
                return "optimal"
            leave = -1
            best_ratio = float("inf")
            for i in range(m):
                a_ij = tableau[i][enter]
                if a_ij > 1e-9:
                    q = tableau[i][total_cols] / a_ij
                    if q < best_ratio - 1e-12 or (
                        q <= best_ratio + 1e-12 and (leave < 0 or basis[i] < basis[leave])
                    ):
                        best_ratio = q
                        leave = i
            if leave < 0:
                return "unbounded"
            pivot(leave, enter)
        return "iterlimit"

    if n_a > 0:
        c1 = [1.0 if is_art[j] else 0.0 for j in range(total_cols)]
        simplex(c1, [True] * total_cols)
        infeas = sum(tableau[i][total_cols] for i in range(m) if is_art[basis[i]])
        if infeas > 1e-7:
            return {"status": "infeasible"}
        for i in range(m):
            if is_art[basis[i]]:
                for j in range(total_cols):
                    if not is_art[j] and abs(tableau[i][j]) > 1e-7:
                        pivot(i, j)
                        break

    c2 = [0.0] * total_cols
    for j in range(n):
        c2[j] = float(c[j])
    st = simplex(c2, [not is_art[j] for j in range(total_cols)])
    if st != "optimal":
        return {"status": st}

    x = [0.0] * n
    for i in range(m):
        if basis[i] < n:
            x[basis[i]] = max(0.0, tableau[i][total_cols])
    return {"status": "optimal", "x": x}


def solve_box(
    keys: tuple[str, ...],
    box: dict[str, tuple[float, float]],
    cost: dict[str, float],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Solve LP with box bounds lo <= x_k <= hi."""
    for k in keys:
        if not (box[k][0] <= box[k][1] + 1e-9):
            return {"status": "infeasible"}

    free = [k for k in keys if box[k][1] - box[k][0] > 1e-9]
    lp_rows: list[dict[str, Any]] = []
    for r in rows:
        b = float(r["b"])
        coef: dict[str, float] = r["coef"]
        for k, v in coef.items():
            b -= v * box[k][0]
        a = [float(coef.get(k, 0.0)) for k in free]
        if all(v == 0.0 for v in a):
            op = r["op"]
            ok = (b >= -1e-7) if op == "<=" else (b <= 1e-7) if op == ">=" else (abs(b) <= 1e-7)
            if not ok:
                return {"status": "infeasible"}
            continue
        lp_rows.append({"a": a, "op": r["op"], "b": b})

    for j, k in enumerate(free):
        a_ub = [1.0 if i == j else 0.0 for i in range(len(free))]
        lp_rows.append({"a": a_ub, "op": "<=", "b": box[k][1] - box[k][0]})

    res = lp_solve([cost[k] for k in free], lp_rows) if free else {"status": "optimal", "x": []}
    if res["status"] != "optimal":
        return res

    x = {k: box[k][0] for k in keys}
    for j, k in enumerate(free):
        x[k] = box[k][0] + float(res["x"][j])
    obj = sum(cost[k] * x[k] for k in keys)
    return {"status": "optimal", "x": x, "obj": obj}


def solve_milp(
    act: dict[str, float],
    inv: dict[str, float],
    cost: dict[str, float],
    rd_bounds: dict[str, tuple[float, float]],
    bu_bounds: dict[str, tuple[float, float]],
    bu2_zone1: tuple[float, float],
    bu2_zone2: tuple[float, float],
    inv_bounds: dict[str, tuple[float, float]],
    hours: int,
) -> dict[str, Any]:
    """Enumerate the 24 discrete B/U on/off & OLE2 zone states and solve each exact LP."""
    net_balance = sum(act[k] for k in BU_KEYS) - sum(act[k] for k in RD_KEYS)
    rows: list[dict[str, Any]] = [
        {
            "coef": {
                "BU1": 1.0,
                "BU2": 1.0,
                "BU3": 1.0,
                "BU4": 1.0,
                "RD1": -1.0,
                "RD21": -1.0,
                "RD22": -1.0,
                "RD3": -1.0,
                "RD4": -1.0,
            },
            "op": "=",
            "b": net_balance,
        }
    ]
    for t in TANK_KEYS:
        rd_list: tuple[str, ...] = TANKS[t]["rd"]  # type: ignore[assignment]
        bu_key: str = TANKS[t]["bu"]  # type: ignore[assignment]
        coef = {k: 1.0 for k in rd_list}
        coef[bu_key] = -1.0
        rows.append({"coef": coef, "op": ">=", "b": (inv_bounds[t][0] - inv[t]) / hours})
        rows.append({"coef": coef, "op": "<=", "b": (inv_bounds[t][1] - inv[t]) / hours})

    best: dict[str, Any] | None = None
    for y1 in (0, 1):
        for y3 in (0, 1):
            for y4 in (0, 1):
                for z2 in (0, 1, 2):
                    box: dict[str, tuple[float, float]] = {k: rd_bounds[k] for k in RD_KEYS}
                    box["BU1"] = (max(0.0, bu_bounds["BU1"][0]), bu_bounds["BU1"][1]) if y1 else (0.0, 0.0)
                    box["BU3"] = (max(0.0, bu_bounds["BU3"][0]), bu_bounds["BU3"][1]) if y3 else (0.0, 0.0)
                    box["BU4"] = (max(0.0, bu_bounds["BU4"][0]), bu_bounds["BU4"][1]) if y4 else (0.0, 0.0)
                    if z2 == 1:
                        box["BU2"] = (max(0.0, bu2_zone1[0]), min(bu2_zone1[1], bu2_zone2[1]))
                    elif z2 == 2:
                        box["BU2"] = (max(0.0, bu2_zone2[0]), bu2_zone2[1])
                    else:
                        box["BU2"] = (0.0, 0.0)
                    r = solve_box(ALL_KEYS, box, cost, rows)
                    if r["status"] == "optimal" and (best is None or r["obj"] < best["obj"] - 1e-6):
                        best = {**r, "on": {"BU1": y1, "BU3": y3, "BU4": y4}, "zone": z2}

    if best is None:
        net_in = -net_balance
        space = sum(inv_bounds[t][1] - inv[t] for t in TANK_KEYS)
        room = sum(inv[t] - inv_bounds[t][0] for t in TANK_KEYS)
        note = (
            f"No feasible solution. Fixed network: R/D - B/U = {net_in:+.2f} T/H "
            f"({net_in * hours:+.0f} T over {hours} h); total free tank space {space:,.0f} T, "
            f"usable stock above Min {room:,.0f} T (tank Min/Max + flow bounds cannot all be met)."
        )
        return {"ok": False, "N": net_balance, "note": note}
    return {"ok": True, "N": net_balance, **best}


def project_inventory(inv_now: float, flows: dict[str, float], tank: str, hours: int) -> float:
    rd_list: tuple[str, ...] = TANKS[tank]["rd"]  # type: ignore[assignment]
    bu_key: str = TANKS[tank]["bu"]  # type: ignore[assignment]
    delta = sum(flows[k] for k in rd_list) - flows[bu_key]
    return inv_now + delta * hours


def run_optimization(req: OptimizeRequest, store: HistoricalDataStore = DATA_STORE) -> OptimizeResponse:
    """Resolve date/mode/RUN-SD defaults, execute exact MILP, and build OptimizeResponse."""
    defaults = DefaultConfig()
    date_used = req.date or (store.dates[-1] if store.dates else None)
    warnings: list[str] = []

    if req.actual_flows is not None and req.inventories is not None:
        act = {k: float(req.actual_flows[k]) for k in ALL_KEYS}
        inv = {t: float(req.inventories[t]) for t in TANK_KEYS}
    else:
        if date_used is None:
            raise ValueError("Either date or explicit actual_flows & inventories must be provided.")
        raw_act, raw_inv = store.values_for(date_used)
        missing = [k for k in ALL_KEYS if raw_act.get(k) is None] + [
            f"INV_{t}" for t in TANK_KEYS if raw_inv.get(t) is None
        ]
        if missing:
            raise ValueError(f"Missing actual values on {date_used}: {', '.join(missing)}")
        act = {k: float(raw_act[k]) for k in ALL_KEYS}  # type: ignore[arg-type]
        inv = {t: float(raw_inv[t]) for t in TANK_KEYS}  # type: ignore[arg-type]

    # Resolve OLE2/2 feed mode
    mode_used: FeedMode = req.mode
    mode_src_label = "Manual"
    if req.mode_source == "Auto" and date_used and date_used in store.dates:
        tbl = store.build_mode_table("Auto", req.mode)
        entry = tbl[store.dates.index(date_used)]
        mode_used = entry["used"]
        mode_src_label = str(entry["src"])
        if mode_src_label.startswith("Fallback"):
            warnings.append(f"OLE2/2 feed mode on {date_used} fell back to {mode_used} ({entry['fb_from']}).")

    # Resolve RUN / SD states
    run_states: dict[str, PlantRunStatus]
    if date_used and date_used in store.dates:
        run_states = store.run_states_for(date_used, req.sd_threshold, req.run_overrides)
    else:
        run_states = {k: req.run_overrides.get(k, "RUN") for k in RD_KEYS}

    sd_list = [k for k in RD_KEYS if run_states[k] == "SD"]
    if sd_list:
        warnings.append(f"Plant SD active on {', '.join(sd_list)} -> R/D Min = Max = 0.")

    base_cost = dict(req.cost or defaults.cost)
    mode_costs = req.mode_cost or defaults.mode_cost
    unit_cost: dict[str, float] = {
        **base_cost,
        "RD22": float(mode_costs[mode_used].RD22),
        "BU2": float(mode_costs[mode_used].BU2),
    }

    raw_rd_b = dict(req.rd_bounds or defaults.rd_bounds)
    eff_rd_b: dict[str, tuple[float, float]] = {
        k: (0.0, 0.0) if run_states[k] == "SD" else raw_rd_b[k] for k in RD_KEYS
    }
    bu_b = dict(req.bu_bounds or defaults.bu_bounds)
    bu2_z1 = req.bu2_zone1 or defaults.bu2_zone1
    bu2_z2 = req.bu2_zone2 or defaults.bu2_zone2
    inv_b = dict(req.inv_bounds or defaults.inv_bounds)
    hours = req.days * 24

    res = solve_milp(act, inv, unit_cost, eff_rd_b, bu_b, bu2_z1, bu2_z2, inv_b, hours)
    actual_cost_day = sum(unit_cost[k] * act[k] for k in ALL_KEYS) * 24.0

    projections: list[TankProjection] = []
    if res["ok"]:
        opt_x: dict[str, float] = {k: round(float(res["x"][k]), 4) for k in ALL_KEYS}
        opt_cost_day = float(res["obj"]) * 24.0
        benefit_day = actual_cost_day - opt_cost_day
        saving_pct = (benefit_day / actual_cost_day * 100.0) if actual_cost_day > 0 else 0.0
        bu_states = {
            "BU1": "ON" if res["on"]["BU1"] else "OFF",
            "BU2": ["OFF", "Zone 1", "Zone 2"][res["zone"]],
            "BU3": "ON" if res["on"]["BU3"] else "OFF",
            "BU4": "ON" if res["on"]["BU4"] else "OFF",
        }
        for t in TANK_KEYS:
            projections.append(
                TankProjection(
                    tank=t,
                    current_t=round(inv[t], 2),
                    min_t=inv_b[t][0],
                    max_t=inv_b[t][1],
                    actual_end_t=round(project_inventory(inv[t], act, t, hours), 2),
                    optimal_end_t=round(project_inventory(inv[t], res["x"], t, hours), 2),
                    daily_optimal_t=[
                        round(project_inventory(inv[t], res["x"], t, d * 24), 2)
                        for d in range(1, req.days + 1)
                    ],
                )
            )
        return OptimizeResponse(
            date=date_used,
            feasible=True,
            status="OPTIMAL",
            days=req.days,
            hours=hours,
            network_balance_th=round(float(res["N"]), 4),
            mode_used=mode_used,
            mode_source_label=mode_src_label,
            run_states=run_states,
            actual_flows={k: round(act[k], 4) for k in ALL_KEYS},
            optimal_flows=opt_x,
            bu_states=bu_states,
            unit_costs_thb_t=unit_cost,
            actual_cost_thb_day=round(actual_cost_day, 2),
            optimal_cost_thb_day=round(opt_cost_day, 2),
            benefit_thb_day=round(benefit_day, 2),
            saving_pct=round(saving_pct, 2),
            tank_projections=projections,
            warnings=warnings,
        )

    for t in TANK_KEYS:
        projections.append(
            TankProjection(
                tank=t,
                current_t=round(inv[t], 2),
                min_t=inv_b[t][0],
                max_t=inv_b[t][1],
                actual_end_t=round(project_inventory(inv[t], act, t, hours), 2),
            )
        )
    return OptimizeResponse(
        date=date_used,
        feasible=False,
        status="INFEASIBLE",
        days=req.days,
        hours=hours,
        network_balance_th=round(float(res["N"]), 4),
        mode_used=mode_used,
        mode_source_label=mode_src_label,
        run_states=run_states,
        actual_flows={k: round(act[k], 4) for k in ALL_KEYS},
        unit_costs_thb_t=unit_cost,
        actual_cost_thb_day=round(actual_cost_day, 2),
        tank_projections=projections,
        infeasibility_note=str(res["note"]),
        warnings=warnings,
    )
