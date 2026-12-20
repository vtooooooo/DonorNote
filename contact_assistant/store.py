"""Storage for approved records plus an append-only audit log.

Works with SQLite (default) or Postgres through SQLAlchemy Core. The audit log is
protected by database triggers on both backends, so even direct SQL cannot edit it.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime

from sqlalchemy import Column, Integer, MetaData, String, Table, Text, create_engine, event, insert, inspect, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine

from .logging_setup import get_logger
from .schema import ContactReportExtraction

log = get_logger("store")
metadata = MetaData()

contact_reports = Table(
    "contact_reports", metadata,
    Column("report_id", String(64), primary_key=True),
    Column("constituent_id", String(16), index=True),
    Column("meeting_date", String(10), nullable=False),
    Column("officer", String(128), nullable=False),
    Column("redacted_note", Text, nullable=False),
    Column("engine", String(16), nullable=False),
    Column("interests", Text, nullable=False),
    Column("school", String(64)),
    Column("class_year", Integer),
    Column("sentiment", String(16), nullable=False),
    Column("gift_signal", String(16), nullable=False),
    Column("next_step", String(32), nullable=False),
    Column("follow_up_date", String(10)),
    Column("sensitive", Integer, nullable=False),
    Column("summary", Text, nullable=False),
    Column("approved_by", String(128), nullable=False),
    Column("approved_at", String(32), nullable=False),
    Column("airtable_record_id", String(32)),
)

audit_log = Table(
    "audit_log", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("at", String(32), nullable=False),
    Column("report_id", String(64), nullable=False),
    Column("reviewer", String(128), nullable=False),
    Column("action", String(32), nullable=False),
    Column("detail", Text),
)

SQLITE_TRIGGERS = [
    "CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log "
    "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log "
    "BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;",
]
POSTGRES_TRIGGERS = [
    """CREATE OR REPLACE FUNCTION audit_log_append_only() RETURNS trigger AS $$
       BEGIN RAISE EXCEPTION 'audit_log is append-only'; END; $$ LANGUAGE plpgsql;""",
    "DROP TRIGGER IF EXISTS audit_no_change ON audit_log;",
    "CREATE TRIGGER audit_no_change BEFORE UPDATE OR DELETE ON audit_log "
    "FOR EACH ROW EXECUTE FUNCTION audit_log_append_only();",
]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, url_or_path: str = "sqlite:///contact_reports.db", engine: Engine | None = None):
        url = url_or_path if "://" in str(url_or_path) else f"sqlite:///{url_or_path}"
        self.engine = engine or create_engine(url, pool_pre_ping=True, future=True)
        self.backend = self.engine.dialect.name
        if self.backend == "sqlite":
            @event.listens_for(self.engine, "connect")
            def _fk_on(dbapi_conn, _):  # noqa: ANN001
                dbapi_conn.execute("PRAGMA journal_mode=WAL")
        metadata.create_all(self.engine)
        self._migrate()
        with self.engine.begin() as conn:
            for stmt in SQLITE_TRIGGERS if self.backend == "sqlite" else POSTGRES_TRIGGERS:
                conn.execute(text(stmt))
        log.info("store ready", extra={"backend": self.backend})

    def _migrate(self) -> None:
        """Add columns introduced after a database was first created (works on SQLite and Postgres)."""
        existing = {c["name"] for c in inspect(self.engine).get_columns("contact_reports")}
        with self.engine.begin() as conn:
            if "constituent_id" not in existing:
                conn.execute(text("ALTER TABLE contact_reports ADD COLUMN constituent_id VARCHAR(16)"))
                log.info("migration applied", extra={"migration": "add constituent_id"})

    # -- writes -----------------------------------------------------------------
    def _log(self, conn, report_id: str, reviewer: str, action: str, detail: dict | None = None) -> None:
        conn.execute(insert(audit_log).values(at=_now(), report_id=report_id, reviewer=reviewer, action=action,
                                              detail=json.dumps(detail, default=str) if detail else None))

    def approve(self, report_id: str, meeting_date: str, officer: str, redacted_note: str, engine: str,
                x: ContactReportExtraction, reviewer: str, edited_fields: list[str] | None = None,
                constituent_id: str | None = None) -> None:
        x = ContactReportExtraction.model_validate(x.model_dump())  # re-validate after reviewer edits
        row = dict(report_id=report_id, constituent_id=constituent_id, meeting_date=meeting_date, officer=officer, redacted_note=redacted_note,
                   engine=engine, interests=json.dumps(x.interests), school=x.school, class_year=x.class_year,
                   sentiment=x.sentiment, gift_signal=x.gift_signal, next_step=x.next_step,
                   follow_up_date=x.follow_up_date.isoformat() if x.follow_up_date else None,
                   sensitive=int(x.sensitive), summary=x.summary, approved_by=reviewer, approved_at=_now(),
                   airtable_record_id=None)
        ins = (pg_insert if self.backend == "postgresql" else sqlite_insert)(contact_reports).values(**row)
        upsert = ins.on_conflict_do_update(index_elements=["report_id"],
                                           set_={k: ins.excluded[k] for k in row if k != "report_id"})
        with self.engine.begin() as conn:
            conn.execute(upsert)
            self._log(conn, report_id, reviewer, "approved", {"engine": engine, "edited_fields": edited_fields or []})
        log.info("record approved", extra={"report_id": report_id, "engine": engine, "edited": len(edited_fields or [])})

    def reject(self, report_id: str, reviewer: str, reason: str) -> None:
        with self.engine.begin() as conn:
            self._log(conn, report_id, reviewer, "rejected", {"reason": reason})
        log.info("record rejected", extra={"report_id": report_id})

    def mark_synced(self, mapping: dict[str, str], actor: str = "airtable-sync") -> None:
        if not mapping:
            return
        with self.engine.begin() as conn:
            for report_id, airtable_id in mapping.items():
                conn.execute(contact_reports.update().where(contact_reports.c.report_id == report_id)
                             .values(airtable_record_id=airtable_id))
                self._log(conn, report_id, actor, "synced_to_airtable", {"airtable_record_id": airtable_id})

    # -- reads ------------------------------------------------------------------
    def _rows(self, stmt) -> list[dict]:
        with self.engine.connect() as conn:
            return [dict(r._mapping) for r in conn.execute(stmt)]

    def records(self) -> list[dict]:
        return self._rows(select(contact_reports).order_by(contact_reports.c.meeting_date))

    def unsynced(self) -> list[dict]:
        return self._rows(select(contact_reports).where(contact_reports.c.airtable_record_id.is_(None)))

    def audit(self) -> list[dict]:
        return self._rows(select(audit_log).order_by(audit_log.c.id))

    def ping(self) -> bool:
        with self.engine.connect() as conn:
            return conn.execute(text("SELECT 1")).scalar() == 1

    def export_csv(self) -> str:
        rows = self.records()
        buf = io.StringIO()
        if rows:
            w = csv.DictWriter(buf, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        return buf.getvalue()
