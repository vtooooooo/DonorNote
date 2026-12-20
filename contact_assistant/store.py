"""SQLite storage with an append-only audit log. Only reviewer-approved records are saved."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .schema import ContactReportExtraction

SCHEMA = """
CREATE TABLE IF NOT EXISTS contact_reports (
    report_id TEXT PRIMARY KEY,
    meeting_date TEXT NOT NULL,
    officer TEXT NOT NULL,
    redacted_note TEXT NOT NULL,
    engine TEXT NOT NULL,
    interests TEXT NOT NULL,
    school TEXT,
    class_year INTEGER,
    sentiment TEXT NOT NULL,
    gift_signal TEXT NOT NULL,
    next_step TEXT NOT NULL,
    follow_up_date TEXT,
    sensitive INTEGER NOT NULL,
    summary TEXT NOT NULL,
    approved_by TEXT NOT NULL,
    approved_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    report_id TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


class Store:
    def __init__(self, path: str | Path = "contact_reports.db"):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.executescript(SCHEMA)

    def _log(self, report_id: str, reviewer: str, action: str, detail: dict | None = None) -> None:
        self.conn.execute(
            "INSERT INTO audit_log (at, report_id, reviewer, action, detail) VALUES (?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), report_id, reviewer, action,
             json.dumps(detail, default=str) if detail else None),
        )

    def approve(self, report_id: str, meeting_date: str, officer: str, redacted_note: str, engine: str,
                x: ContactReportExtraction, reviewer: str, edited_fields: list[str] | None = None) -> None:
        x = ContactReportExtraction.model_validate(x.model_dump())  # re-validate after reviewer edits
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO contact_reports VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (report_id, meeting_date, officer, redacted_note, engine, json.dumps(x.interests), x.school,
                 x.class_year, x.sentiment, x.gift_signal, x.next_step,
                 x.follow_up_date.isoformat() if x.follow_up_date else None, int(x.sensitive), x.summary,
                 reviewer, now),
            )
            self._log(report_id, reviewer, "approved", {"engine": engine, "edited_fields": edited_fields or []})

    def reject(self, report_id: str, reviewer: str, reason: str) -> None:
        with self.conn:
            self._log(report_id, reviewer, "rejected", {"reason": reason})

    def records(self) -> list[dict]:
        cur = self.conn.execute("SELECT * FROM contact_reports ORDER BY meeting_date")
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def audit(self) -> list[dict]:
        cur = self.conn.execute("SELECT * FROM audit_log ORDER BY id")
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def export_csv(self) -> str:
        rows = self.records()
        buf = io.StringIO()
        if rows:
            w = csv.DictWriter(buf, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        return buf.getvalue()
