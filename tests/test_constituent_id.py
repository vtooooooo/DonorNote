import json
import sqlite3
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

from contact_assistant.airtable_sync import to_fields
from contact_assistant.claude_engine import ClaudeEngine
from contact_assistant.logging_setup import configure_logging
from contact_assistant.pipeline import process
from contact_assistant.schema import ContactReport, ContactReportExtraction
from contact_assistant.store import Store

CID = "CON-1042"


def report(note="Ann Lee asked for a scholarship proposal. Follow up March 16.", cid=CID):
    return ContactReport(report_id="ID-1", constituent_id=cid, constituent_name="Ann Lee",
                         meeting_date=date(2026, 3, 2), officer="o", note=note)


def test_validation_and_normalization():
    assert report(cid=" con-1042 ").constituent_id == CID
    assert report(cid=None).constituent_id is None
    assert report(cid="").constituent_id is None
    for bad in ("1042", "CON-12", "CON-ABCD", "CON-123456789", "XYZ-1042"):
        with pytest.raises(ValidationError):
            report(cid=bad)


def test_id_typed_into_note_is_redacted():
    res = process(report(note=f"Ann Lee ({CID}) asked for a proposal."))
    assert CID not in res.redacted_note and "[CONSTITUENT_ID]" in res.redacted_note
    assert res.report.constituent_id == CID  # still carried in its own field


def test_id_never_sent_to_claude():
    calls = []

    def parse(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(parsed_output=ContactReportExtraction(confidence=0.9), stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1))

    engine = ClaudeEngine(client=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    process(report(note=f"Ann Lee ({CID}) asked for a proposal."), engine="claude", claude=engine)
    assert CID not in json.dumps(calls, default=str) and "1042" not in json.dumps(calls, default=str)


def test_id_never_logged(tmp_path, capsys):
    configure_logging("DEBUG", json_format=True)
    s = Store(f"sqlite:///{tmp_path / 'l.db'}")
    res = process(report())
    s.approve("ID-1", "2026-03-02", "o", res.redacted_note, "rules", res.extraction, "rev", constituent_id=CID)
    out = capsys.readouterr().out
    assert "record approved" in out and CID not in out
    assert all(CID not in json.dumps(a) for a in s.audit())


def test_stored_exported_and_mapped(tmp_path):
    s = Store(f"sqlite:///{tmp_path / 's.db'}")
    res = process(report())
    s.approve("ID-1", "2026-03-02", "o", res.redacted_note, "rules", res.extraction, "rev", constituent_id=CID)
    row = s.records()[0]
    assert row["constituent_id"] == CID
    assert "constituent_id" in s.export_csv() and CID in s.export_csv()
    assert to_fields(row)["Constituent ID"] == CID


def test_migrates_old_database(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE contact_reports (report_id TEXT PRIMARY KEY, meeting_date TEXT NOT NULL, officer TEXT NOT NULL, "
                "redacted_note TEXT NOT NULL, engine TEXT NOT NULL, interests TEXT NOT NULL, school TEXT, class_year INTEGER, "
                "sentiment TEXT NOT NULL, gift_signal TEXT NOT NULL, next_step TEXT NOT NULL, follow_up_date TEXT, "
                "sensitive INTEGER NOT NULL, summary TEXT NOT NULL, approved_by TEXT NOT NULL, approved_at TEXT NOT NULL, "
                "airtable_record_id TEXT)")
    con.execute("INSERT INTO contact_reports VALUES ('OLD-1','2026-01-01','o','n','rules','[]',NULL,NULL,'neutral','none',"
                "'none',NULL,0,'s','rev','2026-01-01',NULL)")
    con.commit()
    con.close()
    s = Store(f"sqlite:///{path}")
    rows = s.records()
    assert rows[0]["report_id"] == "OLD-1" and rows[0]["constituent_id"] is None


def test_app_accepts_and_rejects_ids(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTACT_DB", str(tmp_path / "app.db"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    app = str(Path(__file__).resolve().parent.parent / "app.py")
    at = AppTest.from_file(app, default_timeout=30).run()
    form_inputs = {t.label: t for t in at.text_input}
    form_inputs["Constituent ID (optional)"].set_value("bad-id")
    at.text_area[0].set_value("Ann asked for a proposal.")
    [b for b in at.button if b.label == "Extract"][0].click().run()
    assert any("CON-1042" in e.value for e in at.error)

    form_inputs = {t.label: t for t in at.text_input}
    form_inputs["Constituent ID (optional)"].set_value("CON-2001")
    [b for b in at.button if b.label == "Extract"][0].click().run()
    assert not at.exception and any("added to the review queue" in s.value for s in at.success)
    assert any("CON-2001" in e.label for e in at.expander)
