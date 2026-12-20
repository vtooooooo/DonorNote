import json
import logging
from datetime import date

from contact_assistant.config import load_settings
from contact_assistant.logging_setup import configure_logging
from contact_assistant.pipeline import process
from contact_assistant.schema import ContactReport


def test_defaults(monkeypatch):
    for var in ("DATABASE_URL", "CONTACT_DB", "ANTHROPIC_API_KEY", "AIRTABLE_TOKEN", "AIRTABLE_BASE_ID"):
        monkeypatch.delenv(var, raising=False)
    s = load_settings()
    assert s.storage_backend == "sqlite" and not s.claude_enabled and not s.airtable_enabled


def test_env_overrides_and_secrets_hidden(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db:5432/x")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("AIRTABLE_TOKEN", "pat-secret")
    monkeypatch.setenv("AIRTABLE_BASE_ID", "appXYZ")
    monkeypatch.setenv("REVIEW_THRESHOLD", "0.9")
    s = load_settings()
    assert s.storage_backend == "postgresql" and s.claude_enabled and s.airtable_enabled
    assert s.review_threshold == 0.9
    assert "secret" not in repr(s)


def test_airtable_needs_both_vars(monkeypatch):
    monkeypatch.setenv("AIRTABLE_TOKEN", "pat")
    monkeypatch.delenv("AIRTABLE_BASE_ID", raising=False)
    assert not load_settings().airtable_enabled


def test_logs_are_json_and_contain_no_note_text(capsys):
    configure_logging("INFO", json_format=True)
    report = ContactReport(report_id="L-1", constituent_name="Jane Roe", meeting_date=date(2026, 3, 2),
                           officer="t", note="Jane Roe asked for a scholarship proposal. jane@example.com")
    process(report)
    lines = [json.loads(line) for line in capsys.readouterr().out.strip().splitlines()]
    event = next(e for e in lines if e["event"] == "report processed")
    assert event["report_id"] == "L-1" and event["engine"] == "rules" and "latency_ms" in event
    raw = json.dumps(lines)
    assert "Jane" not in raw and "scholarship" not in raw and "example.com" not in raw
    logging.getLogger().handlers.clear()
