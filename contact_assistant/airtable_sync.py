"""Optional one-way sync of approved records to an Airtable base.

Enabled only when AIRTABLE_TOKEN and AIRTABLE_BASE_ID are set. Uses Airtable's REST API
upsert (PATCH with performUpsert on "Report ID"), so re-running a sync never creates
duplicates. Retries with exponential backoff on rate limits (429) and server errors (5xx).

Only redacted, approved fields are sent; the raw note never leaves the database.
"""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from urllib.parse import quote

import httpx

from .config import Settings
from .logging_setup import get_logger

log = get_logger("airtable")
API = "https://api.airtable.com/v0"
BATCH = 10  # Airtable's per-request record limit
RETRY_STATUS = {429, 500, 502, 503, 504}


class AirtableSyncError(RuntimeError):
    pass


def to_fields(row: dict) -> dict:
    """Map a database row to Airtable field names. Create these columns in the table."""
    fields = {
        "Report ID": row["report_id"],
        "Constituent ID": row.get("constituent_id"),
        "Meeting Date": row["meeting_date"],
        "Gift Officer": row["officer"],
        "Interests": json.loads(row["interests"]) if isinstance(row["interests"], str) else row["interests"],
        "School": row["school"],
        "Class Year": row["class_year"],
        "Sentiment": row["sentiment"],
        "Gift Signal": row["gift_signal"],
        "Next Step": row["next_step"],
        "Follow-up Date": row["follow_up_date"],
        "Sensitive": bool(row["sensitive"]),
        "Summary": row["summary"],
        "Approved By": row["approved_by"],
        "Engine": row["engine"],
    }
    return {k: v for k, v in fields.items() if v is not None}


class AirtableClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        if not settings.airtable_enabled:
            raise AirtableSyncError("Airtable sync is not configured (set AIRTABLE_TOKEN and AIRTABLE_BASE_ID).")
        self.url = f"{API}/{settings.airtable_base_id}/{quote(settings.airtable_table, safe='')}"
        self.max_retries = settings.airtable_max_retries
        self.sleep = sleep
        self.http = http or httpx.Client(timeout=30)
        self.headers = {"Authorization": f"Bearer {settings.airtable_token}", "Content-Type": "application/json"}

    def _request(self, payload: dict) -> dict:
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.http.patch(self.url, headers=self.headers, json=payload)
            except httpx.TransportError as exc:
                status, detail = None, str(exc)
            else:
                if resp.status_code < 300:
                    return resp.json()
                status, detail = resp.status_code, resp.text[:300]
                if status not in RETRY_STATUS:
                    raise AirtableSyncError(f"Airtable rejected the request ({status}): {detail}")
            if attempt == self.max_retries:
                raise AirtableSyncError(f"Airtable request failed after {attempt + 1} attempts ({status}): {detail}")
            delay = 30.0 if status == 429 else min(2 ** attempt, 16)  # Airtable asks for 30s after a 429
            log.warning("airtable retry", extra={"attempt": attempt + 1, "status": status, "delay_s": delay})
            self.sleep(delay)
        raise AssertionError("unreachable")

    def upsert(self, rows: list[dict]) -> dict[str, str]:
        """Upsert rows in batches of 10. Returns {report_id: airtable_record_id}."""
        synced: dict[str, str] = {}
        for i in range(0, len(rows), BATCH):
            batch = rows[i:i + BATCH]
            data = self._request({
                "performUpsert": {"fieldsToMergeOn": ["Report ID"]},
                "typecast": True,
                "records": [{"fields": to_fields(r)} for r in batch],
            })
            for rec in data.get("records", []):
                rid = rec.get("fields", {}).get("Report ID")
                if rid:
                    synced[rid] = rec["id"]
            log.info("airtable batch synced", extra={"batch_size": len(batch), "batch_index": i // BATCH})
            if i + BATCH < len(rows):
                self.sleep(0.25)  # stay under 5 requests/second per base
        return synced


def sync_unsynced(store, settings: Settings, client: AirtableClient | None = None) -> int:
    """Push every approved record that has not been synced yet. Returns how many were synced."""
    rows = store.unsynced()
    if not rows:
        return 0
    client = client or AirtableClient(settings)
    mapping = client.upsert(rows)
    store.mark_synced(mapping)
    missing = {r["report_id"] for r in rows} - set(mapping)
    if missing:
        log.error("airtable sync incomplete", extra={"missing": sorted(missing)})
    return len(mapping)


if __name__ == "__main__":  # python -m contact_assistant.airtable_sync
    from .config import load_settings
    from .logging_setup import configure_logging
    from .store import Store

    s = load_settings()
    configure_logging(s.log_level, s.log_json)
    n = sync_unsynced(Store(s.database_url), s)
    log.info("sync finished", extra={"synced": n})
