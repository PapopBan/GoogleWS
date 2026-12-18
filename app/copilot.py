"""Read-only Gemini 2.5 Flash Operations Copilot with 4-Point SAIF Guardrails & WAF Graceful Degradation."""

from __future__ import annotations

import datetime as dt
import json
import os
import time
import uuid
from collections.abc import Callable
from typing import Any

from app.guardrails import after_model_guardrail, after_tool_guardrail, before_model_guardrail
from app.models import CopilotExplainRequest, CopilotExplainResponse

SYSTEM_INSTRUCTION = (
    "You are an advisory petrochemical Operations Copilot for the Ethylene Network Optimizer "
    "(OLE1, OLE2/1, OLE2/2, OLE3, OLE4). You MUST ground every number strictly in the provided "
    "deterministic MILP solver JSON. Never invent flow rates, costs, or tank levels. "
    "Never instruct autonomous DCS/PLC writes. Return ONLY valid JSON with keys: "
    "'summary' (string), 'key_drivers' (list of 2-4 concise strings), and "
    "'recommendations' (list of 2-3 safe operator What-If suggestions)."
)


class UpstreamDegradedError(RuntimeError):
    """Raised when Vertex AI Gemini is unavailable after bounded retries (WAF-03 / GOV-R13)."""

    def __init__(self, message: str, as_of_timestamp: str) -> None:
        super().__init__(message)
        self.as_of_timestamp = as_of_timestamp


def _call_vertex_gemini(prompt: str) -> str:
    """Invoke Vertex AI Gemini 2.5 Flash in asia-southeast1 with bounded retries."""
    from google import genai
    from google.genai import types

    project = os.getenv("GCP_PROJECT_ID", "ai-sdlc-demo-517710")
    location = os.getenv("AI_REGION", "asia-southeast1")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    client = genai.Client(vertexai=True, project=project, location=location)
    last_err: Exception | None = None
    for attempt in range(2):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.1,
                    max_output_tokens=1024,
                    response_mime_type="application/json",
                ),
            )
            if resp.text:
                return str(resp.text)
            raise RuntimeError("Empty response text from Gemini.")
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt == 0:
                time.sleep(0.4)
    raise RuntimeError(f"Vertex AI Gemini call failed after retries: {last_err}") from last_err


def explain_optimization(
    req: CopilotExplainRequest,
    llm_fn: Callable[[str], str] | None = None,
) -> CopilotExplainResponse:
    """Run 4-point SAIF guardrails around grounded Gemini explanation of solver output."""
    now_iso = dt.datetime.now(dt.UTC).isoformat()
    q_guard = before_model_guardrail(req.question)
    total_counts = dict(q_guard.counts)

    sanitized_note = ""
    if req.scenario_note:
        note_guard = after_tool_guardrail(req.scenario_note)
        sanitized_note = note_guard.text
        for k, v in note_guard.counts.items():
            total_counts[k] = total_counts.get(k, 0) + v

    solver_json = req.optimization_result.model_dump_json()
    prompt = (
        f"Operator Question: {q_guard.text}\n"
        f"Scenario Note: {sanitized_note or 'None'}\n"
        f"Authoritative Deterministic MILP Result JSON:\n{solver_json}\n"
    )

    caller = llm_fn or _call_vertex_gemini
    try:
        raw_out = caller(prompt)
    except Exception as exc:
        raise UpstreamDegradedError(
            f"Vertex AI Gemini Copilot temporarily unavailable: {exc}",
            as_of_timestamp=now_iso,
        ) from exc

    scrubbed = after_model_guardrail(raw_out)
    parsed: dict[str, Any]
    try:
        parsed = json.loads(scrubbed)
    except json.JSONDecodeError:
        parsed = {
            "summary": scrubbed[:600],
            "key_drivers": ["Grounded in deterministic MILP optimization output."],
            "recommendations": ["Review tank bounds and OLE2/2 feed mode before applying changes."],
        }

    return CopilotExplainResponse(
        request_id=str(uuid.uuid4()),
        summary=after_model_guardrail(str(parsed.get("summary", ""))),
        key_drivers=[after_model_guardrail(str(x)) for x in parsed.get("key_drivers", [])][:5],
        recommendations=[after_model_guardrail(str(x)) for x in parsed.get("recommendations", [])][:5],
        redaction_counts=total_counts,
        degraded_mode=False,
        as_of_timestamp=now_iso,
    )
