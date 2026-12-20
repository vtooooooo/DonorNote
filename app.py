"""Streamlit front end: process contact reports, review them, approve to the database.

Run:  streamlit run app.py
All bundled data is synthetic.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from contact_assistant.airtable_sync import AirtableSyncError, sync_unsynced
from contact_assistant.config import load_settings
from contact_assistant.logging_setup import configure_logging
from contact_assistant.pipeline import process
from contact_assistant.schema import INTERESTS, SCHOOLS, ContactReport, ContactReportExtraction
from contact_assistant.store import Store

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "synthetic_contact_reports.jsonl"

st.set_page_config(page_title="DonorNote · Advancement Contact Report Assistant", layout="wide")


settings = load_settings()
configure_logging(settings.log_level, settings.log_json)


@st.cache_resource
def get_store(url: str) -> Store:
    return Store(url)


store = get_store(settings.database_url)
st.session_state.setdefault("queue", {})  # report_id -> Result

st.title("DonorNote")
st.subheader("Advancement Contact Report Assistant")
st.caption("Turns gift-officer notes into structured, reviewed records. **All data shown is synthetic.** "
           "Names, emails, phone numbers and addresses are redacted before extraction.")

with st.sidebar:
    st.header("Settings")
    engines = ["rules"] + (["claude"] if settings.claude_enabled else [])
    engine = st.radio("Extraction engine", engines,
                      format_func=lambda e: "Rules (free, offline)" if e == "rules" else "Claude (API key detected)")
    if not settings.claude_enabled:
        st.info("Claude mode is off. Set ANTHROPIC_API_KEY before launching to enable it.")
    st.caption(f"Storage: **{store.backend}** · Airtable sync: **{'on' if settings.airtable_enabled else 'off'}**")
    reviewer = st.text_input("Reviewer name", value="demo.reviewer")
    st.divider()
    st.markdown("**Review rules**: a record is held when confidence < 0.70, the note is sensitive, "
                "the donor is gift-ready, or a next step has no date. Nothing is saved until a person approves it.")

tab_in, tab_review, tab_saved, tab_eval = st.tabs(["1. Process notes", "2. Review queue", "3. Approved records", "4. Evaluation"])

with tab_in:
    st.subheader("Load synthetic reports")
    rows = [json.loads(line) for line in DATA.open()]
    split = st.selectbox("Dataset split", ["dev", "test", "hard", "all"], index=2,
                         help="'hard' notes use indirect phrasing that the rules engine was never tuned on.")
    chosen = [r for r in rows if split == "all" or r["split"] == split]
    if st.button(f"Process {len(chosen)} reports with {engine}", type="primary"):
        bar = st.progress(0.0)
        for i, r in enumerate(chosen, 1):
            report = ContactReport(**{k: r.get(k) for k in ("report_id", "constituent_id", "constituent_name", "meeting_date", "officer", "note")})
            st.session_state.queue[report.report_id] = process(report, engine=engine)
            bar.progress(i / len(chosen))
        st.success("Done. Open the Review queue tab.")

    st.subheader("Or paste a new note")
    with st.form("new_note"):
        c0, c1, c2, c3 = st.columns(4)
        cid = c0.text_input("Constituent ID (optional)", placeholder="CON-1042",
                            help="Format CON- followed by 4 to 8 digits. Stored with the record; never sent to Claude.")
        name = c1.text_input("Constituent name (used only for redaction)")
        mdate = c2.date_input("Meeting date", value=date.today())
        officer = c3.text_input("Gift officer", value="demo.officer")
        note = st.text_area("Contact report", height=120)
        if st.form_submit_button("Extract") and note.strip():
            rid = f"NEW-{len(st.session_state.queue) + 1:03d}"
            try:
                report = ContactReport(report_id=rid, constituent_id=cid or None, constituent_name=name or "Unknown",
                                       meeting_date=mdate, officer=officer, note=note)
            except ValidationError:
                st.error("Constituent ID must look like CON-1042 (CON- followed by 4 to 8 digits).")
            else:
                st.session_state.queue[rid] = process(report, engine=engine)
                st.success(f"{rid} added to the review queue.")

with tab_review:
    queue = st.session_state.queue
    if not queue:
        st.info("Nothing to review yet. Process some notes first.")
    clean = [rid for rid, res in queue.items() if not res.needs_review]
    held = [rid for rid, res in queue.items() if res.needs_review]
    c1, c2 = st.columns(2)
    c1.metric("Held for review", len(held))
    c2.metric("No issues flagged", len(clean))
    if clean and st.button(f"Approve {len(clean)} unflagged records (reviewer: {reviewer})"):
        for rid in clean:
            res = queue.pop(rid)
            r = res.report
            store.approve(rid, r.meeting_date.isoformat(), r.officer, res.redacted_note, res.engine, res.extraction, reviewer,
                          constituent_id=r.constituent_id)
        st.rerun()

    for rid in held + clean:
        res = queue[rid]
        x = res.extraction or ContactReportExtraction()
        cid_label = res.report.constituent_id or "no constituent ID"
        label = f"{rid} · {cid_label} · {res.engine} · " + ("; ".join(res.review_reasons) if res.needs_review else "no issues flagged")
        with st.expander(label, expanded=False):
            st.markdown(f"**Constituent ID:** {res.report.constituent_id or 'not provided'}")
            st.markdown(f"**Redacted note** ({res.report.meeting_date}, {res.report.officer})")
            st.write(res.redacted_note)
            with st.form(f"f_{rid}"):
                a, b, c = st.columns(3)
                interests = a.multiselect("Interests", INTERESTS, default=x.interests)
                school = a.selectbox("School", [None, *SCHOOLS], index=([None, *SCHOOLS].index(x.school)))
                class_year = a.number_input("Class year (0 = unknown)", 0, 2030, value=x.class_year or 0)
                sentiment = b.selectbox("Sentiment", ["positive", "neutral", "negative"], index=["positive", "neutral", "negative"].index(x.sentiment))
                gifts = ["none", "exploratory", "ready", "declined"]
                gift = b.selectbox("Gift signal", gifts, index=gifts.index(x.gift_signal))
                steps = ["meeting", "proposal", "event_invite", "stewardship_call", "none"]
                step = b.selectbox("Next step", steps, index=steps.index(x.next_step))
                no_date = c.checkbox("No follow-up date", value=x.follow_up_date is None)
                follow = c.date_input("Follow-up date", value=x.follow_up_date or res.report.meeting_date)
                sensitive = c.checkbox("Sensitive", value=x.sensitive)
                summary = st.text_input("Summary", value=x.summary)
                reason = st.text_input("Rejection reason (if rejecting)")
                ok, no = st.columns(2)
                approve = ok.form_submit_button("Approve and save", type="primary")
                reject = no.form_submit_button("Reject")
            if approve:
                edited = x.model_copy(update=dict(interests=interests, school=school, class_year=class_year or None,
                                                  sentiment=sentiment, gift_signal=gift, next_step=step,
                                                  follow_up_date=None if no_date else follow, sensitive=sensitive,
                                                  summary=summary))
                changed = [k for k in edited.model_dump() if edited.model_dump()[k] != x.model_dump()[k]]
                r = res.report
                try:
                    store.approve(rid, r.meeting_date.isoformat(), r.officer, res.redacted_note, res.engine, edited, reviewer, changed,
                                  constituent_id=r.constituent_id)
                    queue.pop(rid)
                    st.rerun()
                except ValueError as exc:
                    st.error(f"Validation failed, not saved: {exc}")
            if reject:
                store.reject(rid, reviewer, reason or "no reason given")
                queue.pop(rid)
                st.rerun()

with tab_saved:
    recs = store.records()
    st.metric("Approved records", len(recs))
    if recs:
        st.dataframe(pd.DataFrame(recs), width="stretch", hide_index=True)
        st.download_button("Download CSV", store.export_csv(), "approved_contact_reports.csv", "text/csv")
        if settings.airtable_enabled:
            pending = len(store.unsynced())
            if st.button(f"Sync {pending} new records to Airtable", disabled=pending == 0):
                try:
                    n = sync_unsynced(store, settings)
                    st.success(f"Synced {n} records to Airtable.")
                except AirtableSyncError as exc:
                    st.error(str(exc))
        else:
            st.caption("Airtable sync is off. Set AIRTABLE_TOKEN and AIRTABLE_BASE_ID to enable it.")
    st.subheader("Audit log (append-only)")
    st.dataframe(pd.DataFrame(store.audit()), width="stretch", hide_index=True)

with tab_eval:
    st.markdown("Scores against hand-labeled **synthetic** notes. Run `python scripts/evaluate.py --engine rules` "
                "(or `--engine claude` with an API key) to regenerate.")
    for eng in ("rules", "claude"):
        f = ROOT / "results" / f"metrics_{eng}.json"
        if not f.exists():
            st.caption(f"No {eng} results yet.")
            continue
        m = json.loads(f.read_text())
        st.subheader(f"{eng} engine")
        acc = pd.DataFrame({s: v["field_accuracy"] for s, v in m["splits"].items()})
        st.dataframe(acc.style.format("{:.0%}"), width="stretch")
        st.json({s: {k: v[k] for k in ("reports", "reports_fully_correct", "routed_to_human_review", "errors_that_skipped_review")}
                 for s, v in m["splits"].items()}, expanded=False)
