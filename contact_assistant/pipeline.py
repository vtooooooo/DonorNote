"""Redact -> extract -> validate -> route. The single entry point the app and scripts use."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError

from . import rules_engine
from .redact import redact
from .schema import ContactReport, ContactReportExtraction

REVIEW_THRESHOLD = 0.7


@dataclass
class Result:
    report: ContactReport
    redacted_note: str
    engine: str
    extraction: ContactReportExtraction | None
    review_reasons: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def needs_review(self) -> bool:
        return bool(self.review_reasons)


def review_reasons(x: ContactReportExtraction | None, error: str | None = None) -> list[str]:
    """Human-oversight rules. A record with any reason is held for a reviewer."""
    if x is None:
        return [f"extraction failed: {error}"]
    reasons = []
    if x.confidence < REVIEW_THRESHOLD:
        reasons.append(f"low confidence ({x.confidence:.2f})")
    if x.sensitive:
        reasons.append("sensitive content: check tone and contact restrictions")
    if x.gift_signal == "ready":
        reasons.append("gift-ready signal: confirm before it reaches the prospect pipeline")
    if x.next_step != "none" and x.follow_up_date is None:
        reasons.append("next step has no follow-up date")
    return reasons


def process(report: ContactReport, engine: str = "rules", claude=None) -> Result:
    redacted = redact(report.note, [report.constituent_name])
    extraction, error = None, None
    try:
        if engine == "claude":
            if claude is None:
                from .claude_engine import ClaudeEngine
                claude = ClaudeEngine()
            extraction = claude.extract(redacted, report.meeting_date)
        else:
            extraction = rules_engine.extract(redacted, report.meeting_date)
    except (ValidationError, RuntimeError) as exc:
        error = str(exc).splitlines()[0]
    return Result(report, redacted, engine, extraction, review_reasons(extraction, error), error)


def as_date(value: str | date) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)
