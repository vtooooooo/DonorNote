"""Redact -> extract -> validate -> route. The single entry point the app and scripts use."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError

from . import rules_engine
from .config import load_settings
from .logging_setup import get_logger
from .redact import redact
from .schema import ContactReport, ContactReportExtraction

log = get_logger("pipeline")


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


def review_reasons(x: ContactReportExtraction | None, error: str | None = None,
                   threshold: float | None = None) -> list[str]:
    """Human-oversight rules. A record with any reason is held for a reviewer."""
    if x is None:
        return [f"extraction failed: {error}"]
    threshold = load_settings().review_threshold if threshold is None else threshold
    reasons = []
    if x.confidence < threshold:
        reasons.append(f"low confidence ({x.confidence:.2f})")
    if x.sensitive:
        reasons.append("sensitive content: check tone and contact restrictions")
    if x.gift_signal == "ready":
        reasons.append("gift-ready signal: confirm before it reaches the prospect pipeline")
    if x.next_step != "none" and x.follow_up_date is None:
        reasons.append("next step has no follow-up date")
    return reasons


def process(report: ContactReport, engine: str = "rules", claude=None) -> Result:
    started = time.perf_counter()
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
        log.warning("extraction failed", extra={"report_id": report.report_id, "engine": engine, "error": error})
    except Exception as exc:  # API outages etc. become review items, never crashes
        error = f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}"
        log.exception("extraction error", extra={"report_id": report.report_id, "engine": engine})
    reasons = review_reasons(extraction, error)
    if extraction is not None:  # applies to every engine: cue present but field empty -> a person checks it
        reasons += [g for g in rules_engine.cue_gaps(redacted, extraction) if g not in reasons]
    result = Result(report, redacted, engine, extraction, reasons, error)
    log.info("report processed", extra={
        "report_id": report.report_id, "engine": engine, "needs_review": result.needs_review,
        "review_reasons": len(result.review_reasons), "confidence": extraction.confidence if extraction else None,
        "latency_ms": round((time.perf_counter() - started) * 1000, 1)})
    return result


def as_date(value: str | date) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)
