# Requirements: DonorNote (Advancement Contact Report Assistant)

## Business requirements

| ID | Requirement |
|---|---|
| BR-1 | Reduce the manual effort of turning gift-officer contact reports into structured CRM fields. |
| BR-2 | Make follow-ups visible, so agreed next steps and dates are not lost in free text. |
| BR-3 | Protect constituent privacy. Personal identifiers must not leave the institution's systems. |
| BR-4 | Keep a person accountable for every record that is saved, with a traceable audit history. |
| BR-5 | Be usable at no cost, with AI as an optional upgrade rather than a dependency. |

## Functional requirements

| ID | Requirement | Implemented in | Verified by |
|---|---|---|---|
| FR-1 | Accept a contact report (constituent, meeting date, officer, note) individually or in bulk. | `app.py` | `tests/test_app.py` |
| FR-2 | Redact emails, phone numbers, street addresses and the constituent's name before extraction. | `redact.py` | `test_redact.py`, `test_claude_engine_with_mocked_client` |
| FR-3 | Extract interests, school, class year, sentiment, gift signal, next step, follow-up date and a sensitivity flag. | `rules_engine.py`, `claude_engine.py` | `test_rules_engine.py`, `scripts/evaluate.py` |
| FR-4 | Restrict categorical fields to controlled vocabularies, and reject invalid values. | `schema.py` | `test_schema_rejects_bad_values` |
| FR-5 | Resolve relative follow-up phrases ("in two weeks", "by Friday") against the meeting date, and ignore past or vague dates. | `dates.py` | `test_dates.py` |
| FR-6 | Hold a record for review when it has low confidence, sensitive content, a gift-ready signal, an undated next step, or a failed extraction. | `pipeline.py` | `test_review_rules`, `test_claude_refusal_goes_to_review` |
| FR-7 | Let a reviewer edit any field, then approve or reject. Re-validate edits before saving. | `app.py`, `store.py` | `test_app.py` |
| FR-8 | Log approvals, edits and rejections to an append-only audit log. | `store.py` | `test_store_approve_reject_and_append_only_audit` |
| FR-9 | Export approved records to CSV. | `store.py`, `app.py` | `test_store_approve_reject_and_append_only_audit` |
| FR-10 | Enable the Claude engine only when an API key is present. Never store the key in the repo. | `config.py`, `claude_engine.py`, `.gitignore` | `test_config_logging.py`, `test_app.py` |
| FR-11 | Store records in SQLite or Postgres, chosen by `DATABASE_URL`, with the same append-only audit guarantees on both. | `store.py` | `test_store_approve_reject_and_append_only_audit[sqlite/postgres]` |
| FR-12 | Optionally upsert approved records to Airtable, retrying rate limits and server errors without creating duplicates. | `airtable_sync.py` | `test_airtable.py` (mocked HTTP), live test pending |
| FR-14 | Accept an optional Constituent ID (`CON-` plus 4 to 8 digits), store, display, export and sync it, and never send it to an AI engine or write it to logs. Migrate existing databases to add the column. | `schema.py`, `store.py`, `app.py`, `airtable_sync.py`, `redact.py` | `test_constituent_id.py` |
| FR-13 | Emit structured JSON logs that contain no note text or personal data. | `logging_setup.py`, `pipeline.py` | `test_logs_are_json_and_contain_no_note_text` |

## Non-functional requirements

- **Security and privacy:** Only redacted text is stored or sent to an API. `.env` and Streamlit secrets are git-ignored.
- **Reliability:** Engine errors and refusals never crash the app. They become review items.
- **Operability:** Configuration comes only from environment variables. The container runs as a non-root user with a health check. CI runs lint, tests against Postgres, and a Docker smoke test.
- **Maintainability:** Both engines share one schema, so adding an engine (for example a local model) does not touch the UI or the database.

## Test plan

1. Unit tests for redaction, date resolution, rule extraction and schema validation.
2. A Claude engine test with a mocked client, which confirms that only redacted text is sent and that refusals are routed to review. This costs nothing.
3. A headless UI test with Streamlit `AppTest`: process the dev split, then bulk-approve unflagged records.
4. Offline evaluation against the hand-labeled gold set, per split (`scripts/evaluate.py`).
5. For the optional Claude run: the same evaluation with `--engine claude`, then a comparison of the hard split against the rules engine.
