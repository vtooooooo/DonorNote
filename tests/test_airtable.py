import json

import httpx
import pytest

from contact_assistant.airtable_sync import AirtableClient, AirtableSyncError, sync_unsynced, to_fields
from contact_assistant.config import Settings
from contact_assistant.pipeline import process
from contact_assistant.schema import ContactReport
from contact_assistant.store import Store

SETTINGS = Settings(airtable_token="pat-test", airtable_base_id="appTEST", airtable_max_retries=3)


def make_client(handler, sleeps):
    return AirtableClient(SETTINGS, http=httpx.Client(transport=httpx.MockTransport(handler)), sleep=sleeps.append)


def echo_ok(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    recs = [{"id": f"rec{r['fields']['Report ID']}", "fields": r["fields"]} for r in body["records"]]
    return httpx.Response(200, json={"records": recs})


def seeded_store(tmp_path, n=3) -> Store:
    s = Store(f"sqlite:///{tmp_path / 'a.db'}")
    for i in range(n):
        r = ContactReport(report_id=f"R{i:02d}", constituent_name="Ann Lee", meeting_date="2026-03-02", officer="o",
                          note="Ann Lee asked for a financial aid proposal. Follow up March 16.")
        res = process(r)
        s.approve(r.report_id, "2026-03-02", "o", res.redacted_note, "rules", res.extraction, "rev")
    return s


def test_request_shape_and_batching(tmp_path):
    seen = []

    def handler(request):
        seen.append(request)
        return echo_ok(request)

    store = seeded_store(tmp_path, n=23)
    assert sync_unsynced(store, SETTINGS, make_client(handler, [])) == 23
    assert len(seen) == 3  # 10 + 10 + 3
    req = seen[0]
    assert req.method == "PATCH" and str(req.url) == "https://api.airtable.com/v0/appTEST/Contact%20Reports"
    assert req.headers["Authorization"] == "Bearer pat-test"
    body = json.loads(req.content)
    assert body["performUpsert"] == {"fieldsToMergeOn": ["Report ID"]} and len(body["records"]) == 10
    assert "redacted_note" not in json.dumps(body) and "Ann" not in json.dumps(body)


def test_marks_synced_and_is_idempotent(tmp_path):
    store = seeded_store(tmp_path)
    client = make_client(echo_ok, [])
    assert sync_unsynced(store, SETTINGS, client) == 3
    assert sync_unsynced(store, SETTINGS, client) == 0
    assert all(r["airtable_record_id"].startswith("rec") for r in store.records())
    assert [a["action"] for a in store.audit()].count("synced_to_airtable") == 3


def test_retries_rate_limit_then_succeeds(tmp_path):
    calls, sleeps = [], []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429 if len(calls) == 1 else 503, text="busy")
        return echo_ok(request)

    assert sync_unsynced(seeded_store(tmp_path), SETTINGS, make_client(handler, sleeps)) == 3
    assert sleeps == [30.0, 2]


def test_client_error_is_not_retried(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(422, json={"error": {"type": "UNKNOWN_FIELD_NAME"}})

    with pytest.raises(AirtableSyncError, match="422"):
        sync_unsynced(seeded_store(tmp_path), SETTINGS, make_client(handler, []))
    assert len(calls) == 1


def test_gives_up_after_max_retries(tmp_path):
    def handler(request):
        raise httpx.ConnectError("network down")

    sleeps = []
    store = seeded_store(tmp_path)
    with pytest.raises(AirtableSyncError, match="after 4 attempts"):
        sync_unsynced(store, SETTINGS, make_client(handler, sleeps))
    assert len(sleeps) == 3 and len(store.unsynced()) == 3  # nothing marked as synced


def test_disabled_without_config():
    with pytest.raises(AirtableSyncError, match="not configured"):
        AirtableClient(Settings())


def test_field_mapping_drops_nulls():
    row = dict(report_id="R1", meeting_date="2026-03-02", officer="o", interests='["arts"]', school=None,
               class_year=None, sentiment="positive", gift_signal="none", next_step="none", follow_up_date=None,
               sensitive=0, summary="s", approved_by="rev", engine="rules")
    f = to_fields(row)
    assert f["Interests"] == ["arts"] and "School" not in f and f["Sensitive"] is False
