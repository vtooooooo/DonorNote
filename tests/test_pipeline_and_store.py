import os
from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from contact_assistant.pipeline import process, review_reasons
from contact_assistant.schema import ContactReport, ContactReportExtraction
from contact_assistant.store import Store

REPORT = ContactReport(report_id="T-1", constituent_name="Jane Roe", meeting_date=date(2026, 3, 2),
                       officer="tester", note="Jane Roe (YC '94) asked for a scholarship proposal. Follow up March 16. jane@example.com")


def test_pipeline_redacts_before_extraction():
    res = process(REPORT)
    assert "Jane" not in res.redacted_note and "example.com" not in res.redacted_note
    assert res.extraction.gift_signal == "ready"
    assert any("gift-ready" in r for r in res.review_reasons)


def test_review_rules():
    ok = ContactReportExtraction(confidence=0.9, next_step="none")
    assert review_reasons(ok) == []
    assert review_reasons(ContactReportExtraction(confidence=0.9, sensitive=True))
    assert review_reasons(ContactReportExtraction(confidence=0.5))
    assert review_reasons(ContactReportExtraction(confidence=0.9, next_step="meeting"))
    assert review_reasons(None, "boom") == ["extraction failed: boom"]


def test_schema_rejects_bad_values():
    with pytest.raises(ValidationError):
        ContactReportExtraction(interests=["yachting"])
    with pytest.raises(ValidationError):
        ContactReportExtraction(class_year=1800)


BACKENDS = ["sqlite"] + (["postgres"] if os.environ.get("TEST_DATABASE_URL") else [])


@pytest.fixture(params=BACKENDS)
def store(request, tmp_path):
    if request.param == "sqlite":
        return Store(f"sqlite:///{tmp_path / 't.db'}")
    from sqlalchemy import text
    s = Store(os.environ["TEST_DATABASE_URL"])
    with s.engine.begin() as conn:  # fresh tables for each test
        conn.execute(text("DROP TABLE IF EXISTS contact_reports, audit_log CASCADE"))
    return Store(os.environ["TEST_DATABASE_URL"])


def test_store_approve_reject_and_append_only_audit(store):
    s = store
    res = process(REPORT)
    s.approve("T-1", "2026-03-02", "tester", res.redacted_note, "rules", res.extraction, "rev", ["summary"])
    s.reject("T-2", "rev", "duplicate")
    assert len(s.records()) == 1 and "Jane" not in s.records()[0]["redacted_note"]
    assert [a["action"] for a in s.audit()] == ["approved", "rejected"]
    assert "report_id" in s.export_csv() and s.ping()
    # re-approving the same report updates it in place (upsert), and is audited again
    s.approve("T-1", "2026-03-02", "tester", res.redacted_note, "rules", res.extraction, "rev2")
    assert len(s.records()) == 1 and s.records()[0]["approved_by"] == "rev2"
    from sqlalchemy import text
    with pytest.raises(Exception, match="append-only"):
        with s.engine.begin() as conn:
            conn.execute(text("DELETE FROM audit_log"))
    with pytest.raises(Exception, match="append-only"):
        with s.engine.begin() as conn:
            conn.execute(text("UPDATE audit_log SET reviewer = 'x'"))


class FakeMessages:
    def __init__(self, parsed, stop_reason="end_turn"):
        self.parsed, self.stop_reason, self.calls = parsed, stop_reason, []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(parsed_output=self.parsed, stop_reason=self.stop_reason,
                               usage=SimpleNamespace(input_tokens=100, output_tokens=50))


def test_claude_engine_with_mocked_client():
    from contact_assistant.claude_engine import ClaudeEngine

    parsed = ContactReportExtraction(interests=["financial_aid"], gift_signal="ready", next_step="proposal",
                                     follow_up_date=date(2026, 3, 16), confidence=0.95)
    fake = SimpleNamespace(messages=FakeMessages(parsed))
    engine = ClaudeEngine(client=fake, model="claude-opus-5-5")
    res = process(REPORT, engine="claude", claude=engine)
    sent = fake.messages.calls[0]["messages"][0]["content"]
    assert "Jane" not in sent and "example.com" not in sent  # redacted before leaving the machine
    assert fake.messages.calls[0]["output_format"] is ContactReportExtraction
    assert res.extraction.next_step == "proposal" and engine.usage["calls"] == 1


def test_claude_refusal_goes_to_review():
    from contact_assistant.claude_engine import ClaudeEngine

    fake = SimpleNamespace(messages=FakeMessages(None, stop_reason="refusal"))
    res = process(REPORT, engine="claude", claude=ClaudeEngine(client=fake))
    assert res.extraction is None and res.needs_review
