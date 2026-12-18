"""Thread-safe Idempotent Dispatch Setpoint Proposal & Escalation Audit Store (v2)."""

from __future__ import annotations

import datetime as dt
import threading
import uuid

from app.guardrails import before_model_guardrail
from app.models import (
    RD_KEYS,
    DispatchAuditSummary,
    DispatchProposalRequest,
    DispatchProposalResponse,
    EscalationTier,
)

ESCALATION_BENEFIT_THRESHOLD_THB = 250_000.0
MAX_AUDIT_ENTRIES = 500


class DispatchAuditStore:
    """In-memory idempotent dispatch proposal ledger with deterministic safety/escalation rules."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_key: dict[str, DispatchProposalResponse] = {}
        self._order: list[str] = []
        self._deduplicated_replays = 0

    def reset(self) -> None:
        with self._lock:
            self._by_key.clear()
            self._order.clear()
            self._deduplicated_replays = 0

    def propose(self, req: DispatchProposalRequest, idempotency_key: str) -> DispatchProposalResponse:
        key = idempotency_key.strip()
        if len(key) < 8 or len(key) > 128:
            raise ValueError("Header 'X-Idempotency-Key' is required and must be 8-128 characters.")

        opt = req.optimization_result
        if not opt.feasible or opt.benefit_thb_day is None:
            raise ValueError("Cannot propose an infeasible optimization result (safety cap enforced).")

        note_guard = before_model_guardrail(req.operator_note) if req.operator_note else None
        sanitized_note = note_guard.text if note_guard else ""
        redaction_counts = dict(note_guard.counts) if note_guard else {}

        with self._lock:
            existing = self._by_key.get(key)
            if existing is not None:
                self._deduplicated_replays += 1
                return existing.model_copy(update={"deduplicated": True})

            reasons: list[str] = []
            if opt.benefit_thb_day > ESCALATION_BENEFIT_THRESHOLD_THB:
                reasons.append(
                    f"Projected benefit {opt.benefit_thb_day:,.0f} THB/day exceeds "
                    f"{ESCALATION_BENEFIT_THRESHOLD_THB:,.0f} THB/day threshold"
                )
            sd_plants = [k for k in RD_KEYS if opt.run_states.get(k) == "SD"]
            if sd_plants:
                reasons.append(f"Shutdown (SD) active on {', '.join(sd_plants)}")

            tier: EscalationTier = "SUPERVISOR_ESCALATION" if reasons else "STANDARD"
            record = DispatchProposalResponse(
                proposal_id=f"DISP-{uuid.uuid4().hex[:8].upper()}",
                idempotency_key=key,
                deduplicated=False,
                escalation_tier=tier,
                escalation_reasons=reasons,
                date=opt.date,
                mode_used=opt.mode_used,
                benefit_thb_day=round(float(opt.benefit_thb_day), 2),
                sanitized_note=sanitized_note,
                redaction_counts=redaction_counts,
                created_at=dt.datetime.now(dt.UTC).isoformat(),
            )
            if len(self._order) >= MAX_AUDIT_ENTRIES:
                evict = self._order.pop(0)
                self._by_key.pop(evict, None)
            self._by_key[key] = record
            self._order.append(key)
            return record

    def summary(self) -> DispatchAuditSummary:
        with self._lock:
            records = [self._by_key[k] for k in reversed(self._order) if k in self._by_key]
            escalations = sum(1 for r in records if r.escalation_tier == "SUPERVISOR_ESCALATION")
            total_ben = sum(r.benefit_thb_day for r in records)
            return DispatchAuditSummary(
                total_proposals=len(records),
                deduplicated_replays=self._deduplicated_replays,
                supervisor_escalations=escalations,
                total_projected_benefit_thb_day=round(total_ben, 2),
                proposals=records,
            )


DISPATCH_AUDIT_STORE = DispatchAuditStore()
