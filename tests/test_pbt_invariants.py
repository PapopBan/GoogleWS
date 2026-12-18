"""Generative Property-Based Tests (Hypothesis) for MILP invariants and SAIF PII redaction."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from app.guardrails import redact_sensitive_text
from app.models import BU_KEYS, RD_KEYS, TANK_KEYS, DefaultConfig
from app.solver import project_inventory, solve_milp


@settings(max_examples=35, deadline=None)
@given(
    rd1=st.floats(min_value=1.8, max_value=5.0),
    rd21=st.floats(min_value=3.5, max_value=14.0),
    rd22=st.floats(min_value=3.5, max_value=18.0),
    rd3=st.floats(min_value=3.0, max_value=22.0),
    rd4=st.floats(min_value=2.5, max_value=18.0),
    bu1=st.sampled_from([0.0, 12.0, 20.0]),
    bu2=st.sampled_from([0.0, 3.5, 20.0]),
    bu3=st.sampled_from([0.0, 25.0]),
    bu4=st.sampled_from([0.0, 20.0]),
    days=st.integers(min_value=1, max_value=5),
)
def test_pbt_milp_feasible_solutions_obey_all_physical_invariants(
    rd1: float,
    rd21: float,
    rd22: float,
    rd3: float,
    rd4: float,
    bu1: float,
    bu2: float,
    bu3: float,
    bu4: float,
    days: int,
) -> None:
    cfg = DefaultConfig()
    act = {
        "RD1": rd1,
        "RD21": rd21,
        "RD22": rd22,
        "RD3": rd3,
        "RD4": rd4,
        "BU1": bu1,
        "BU2": bu2,
        "BU3": bu3,
        "BU4": bu4,
    }
    inv = {"OLE1": 3500.0, "OLE2": 5000.0, "OLE3": 7000.0, "OLE4": 4000.0}
    cost = {**cfg.cost, "RD22": 918.0, "BU2": 264.0}
    hours = days * 24

    res = solve_milp(act, inv, cost, cfg.rd_bounds, cfg.bu_bounds, cfg.bu2_zone1, cfg.bu2_zone2, cfg.inv_bounds, hours)
    if not res["ok"]:
        return

    x = res["x"]
    net_opt = sum(x[k] for k in BU_KEYS) - sum(x[k] for k in RD_KEYS)
    assert abs(net_opt - res["N"]) <= 1e-4

    for k in RD_KEYS:
        lo, hi = cfg.rd_bounds[k]
        assert lo - 1e-5 <= x[k] <= hi + 1e-5

    for t in TANK_KEYS:
        end_inv = project_inventory(inv[t], x, t, hours)
        lo, hi = cfg.inv_bounds[t]
        assert lo - 1e-3 <= end_inv <= hi + 1e-3


@settings(max_examples=50, deadline=None)
@given(
    local=st.from_regex(r"[a-z]{3,8}", fullmatch=True),
    domain=st.from_regex(r"[a-z]{3,8}\.(?:com|org|th)", fullmatch=True),
    token=st.from_regex(r"[A-Za-z0-9]{16,24}", fullmatch=True),
)
def test_pbt_saif_redaction_never_leaks_email_or_bearer_secret(local: str, domain: str, token: str) -> None:
    email = f"{local}@{domain}"
    text = f"Operator {email} sent Bearer {token} for OLE2 triage."
    result = redact_sensitive_text(text)
    assert email not in result.text
    assert token not in result.text
    assert result.counts["email"] >= 1
    assert result.counts["secret"] >= 1


@settings(max_examples=25, deadline=None)
@given(
    key=st.from_regex(r"idem-[a-z0-9]{8,16}", fullmatch=True),
    repeats=st.integers(min_value=2, max_value=6),
)
def test_pbt_dispatch_idempotency_never_double_counts(key: str, repeats: int) -> None:
    from app.data_store import DATA_STORE
    from app.dispatch_audit import DispatchAuditStore
    from app.models import DispatchProposalRequest, OptimizeRequest
    from app.solver import run_optimization

    store = DispatchAuditStore()
    opt = run_optimization(OptimizeRequest(date="2026-11-23", days=3), DATA_STORE)
    req = DispatchProposalRequest(optimization_result=opt, operator_note="PBT check")

    ids = set()
    for idx in range(repeats):
        resp = store.propose(req, key)
        ids.add(resp.proposal_id)
        assert resp.deduplicated is (idx > 0)

    summary = store.summary()
    assert len(ids) == 1
    assert summary.total_proposals == 1
    assert summary.deduplicated_replays == repeats - 1
