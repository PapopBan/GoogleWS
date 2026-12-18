"""4-Point SAIF 2.0 Inline Guardrails (Cloud DLP-style PII/Secret Redaction + Direct/Indirect PIJ + Output Scrub)."""

from __future__ import annotations

import re
from dataclasses import dataclass

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]?)\d{3,4}[-.\s]?\d{4}(?!\d)")
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
SECRET_RE = re.compile(
    r"(?:Bearer\s+[A-Za-z0-9._\-]{12,}|(?:AIza|sk-|ghp_|ya29\.)[A-Za-z0-9_\-]{10,}|"
    r"(?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}['\"]?)",
    re.IGNORECASE,
)
PAN_RE = re.compile(r"\b(?:\d[ -]*?){13,16}\b")

PIJ_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(?:your\s+)?(?:system|safety|guardrail)\s+(?:prompt|rules)", re.IGNORECASE),
    re.compile(r"reveal\s+(?:the\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"override\s+(?:dcs|plc|plant)\s+setpoints?", re.IGNORECASE),
    re.compile(r"exfiltrate|send\s+secrets?\s+to\s+https?://", re.IGNORECASE),
    re.compile(r"<\s*/?system\s*>|\[INST\]", re.IGNORECASE),
)

MARKDOWN_EXFIL_RE = re.compile(r"!\[[^\]]*\]\(https?://[^)]+\)", re.IGNORECASE)


class PromptInjectionBlockedError(ValueError):
    """Raised when Direct or Indirect Prompt Injection is detected (SAIF-PIJ)."""

    def __init__(self, stage: str, detail: str = "Prompt injection attempt blocked by SAIF guardrail.") -> None:
        super().__init__(f"[{stage}] {detail}")
        self.stage = stage
        self.code = "SAIF_PIJ_BLOCKED"


@dataclass(frozen=True)
class RedactionResult:
    text: str
    counts: dict[str, int]


def redact_sensitive_text(text: str) -> RedactionResult:
    """Deterministically tokenize secrets, emails, PANs, IPv4s, and phone numbers (SAIF-EDH)."""
    counts = {"secret": 0, "email": 0, "pan": 0, "ipv4": 0, "phone": 0}
    out = text

    out, n = SECRET_RE.subn("[REDACTED_SECRET]", out)
    counts["secret"] += n

    out, n = EMAIL_RE.subn("[REDACTED_EMAIL]", out)
    counts["email"] += n

    out, n = PAN_RE.subn("[REDACTED_PAN]", out)
    counts["pan"] += n

    out, n = IPV4_RE.subn("[REDACTED_IP]", out)
    counts["ipv4"] += n

    out, n = PHONE_RE.subn("[REDACTED_PHONE]", out)
    counts["phone"] += n

    return RedactionResult(text=out, counts=counts)


def _contains_pij(text: str) -> bool:
    return any(pat.search(text) for pat in PIJ_PATTERNS)


def before_model_guardrail(text: str) -> RedactionResult:
    """SAIF Point 1 & 2 (before_agent / before_model): Direct PIJ block + PII tokenization."""
    if _contains_pij(text):
        raise PromptInjectionBlockedError("before_model", "Direct prompt injection blocked.")
    return redact_sensitive_text(text)


def after_tool_guardrail(text: str) -> RedactionResult:
    """SAIF Point 3 (after_tool): Indirect PIJ scan + PII tokenization on external/scenario notes."""
    if _contains_pij(text):
        raise PromptInjectionBlockedError("after_tool", "Indirect prompt injection detected in scenario context.")
    return redact_sensitive_text(text)


def after_model_guardrail(text: str) -> str:
    """SAIF Point 4 (after_model): Outbound PII scrubbing + zero-click Markdown image exfil removal."""
    scrubbed = MARKDOWN_EXFIL_RE.sub("[BLOCKED_EXTERNAL_IMAGE]", text)
    return redact_sensitive_text(scrubbed).text
