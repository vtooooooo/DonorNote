# DonorNote: technical details

The [README](../README.md) is the short version. This page holds everything else: the full stack,
configuration, verification status, complete results and the change log.
All data in this repository is synthetic. DonorNote is production-style, and it has not been run in production.

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| UI | Streamlit | Fast internal tools that non-technical staff can use |
| Validation | Pydantic v2 | One schema shared by every engine, the UI and the database |
| AI (optional) | Claude API, structured outputs | Output is parsed directly into the schema. Refusals and errors become review items. |
| Storage | SQLAlchemy Core, SQLite or Postgres | SQLite needs zero setup. Postgres is for a shared deployment. The audit log is append-only on both, enforced by database triggers. |
| Integration (optional) | Airtable REST API via httpx | Idempotent upsert on "Report ID", batches of 10, backoff on 429 and 5xx errors |
| Config | Environment variables only | No secrets in code. See [`.env.example`](../.env.example). |
| Observability | JSON logs to stdout | Logs carry ids, counts and latency, never note text or personal data |
| Packaging | Docker and docker-compose | Non-root user, health check, Postgres service |
| CI | GitHub Actions | Ruff lint, pytest on Python 3.11 to 3.13 against a real Postgres service, then a Docker build and health check |

## Configuration

**Optional integrations** are switched on by environment variables:

| Variable | Effect |
|---|---|
| `DATABASE_URL` | Any SQLAlchemy URL, for example `postgresql+psycopg://user:pass@host:5432/db`. The default is a local SQLite file. |
| `ANTHROPIC_API_KEY`, `CLAUDE_MODEL` | Adds the Claude engine. The default model is `claude-opus-5-5` at low effort. |
| `AIRTABLE_TOKEN`, `AIRTABLE_BASE_ID`, `AIRTABLE_TABLE` | Adds a "Sync to Airtable" button and `python -m contact_assistant.airtable_sync`. |
| `REVIEW_THRESHOLD`, `LOG_LEVEL`, `LOG_JSON` | Review policy and logging |

For Airtable, create a table named `Contact Reports` with these fields: Report ID (text), Constituent ID (text), Meeting Date
(date), Gift Officer (text), Interests (multiple select), School (single select), Class Year (number),
Sentiment, Gift Signal and Next Step (single select), Follow-up Date (date), Sensitive (checkbox),
Summary (long text), Approved By (text), Engine (text).

## What has been verified

**Verified in development:**
- 41 tests pass (40 when no Postgres is available). They cover redaction, dates, rules, schema validation, config, the logging privacy
  check, the Claude engine with a mocked client, and the Airtable client against a mocked HTTP API
  (request shape, batching, retries, no retry on 4xx, idempotency). They also run the Store against
  both SQLite and a real Postgres 16 instance, plus a headless UI test.
- `ruff check` passes, and the workflow file passes `actionlint`.
- The Docker image builds. `docker compose` starts the app with Postgres, the container health
  check reports healthy, and a record processed inside the container was saved to Postgres.
- The GitHub Actions workflow passed on its first run: lint, tests on Python 3.11, 3.12 and 3.13
  against Postgres, and the Docker build and health check.
- The Claude engine ran against the real API on all 52 notes (results below).

**Not yet tested** (see the checklist below): the live Airtable sync against a real base and the
hosted Streamlit Cloud deploy.

## Launch checklist

- [x] Push to GitHub and confirm the CI workflow passes on the first run.
- [ ] Deploy the rules-only demo on Streamlit Community Cloud and check that the link loads.
- [ ] Optional: create the Airtable table above, set the three `AIRTABLE_*` variables locally, approve a
      few records, click Sync, and confirm that they appear and that a second sync creates no duplicates.
- [x] Optional: set `ANTHROPIC_API_KEY`, run `python scripts/evaluate.py --engine claude`, and fill in
      the Claude table below.

## Full results (synthetic data)

The gold labels were written by hand. The dataset has three splits:

- **dev (20):** notes used while writing the rules.
- **test (20):** written alongside the dev notes by the same author. This is in-distribution, so the
  rules' scores here are optimistic.
- **hard (12):** written *after* the rules were frozen, with indirect phrasing ("she hinted she'd like
  to do something for the team", "draft something she can show her accountant"). The rules were not
  changed after seeing these notes.

**Rules engine** (from [`results/metrics_rules.json`](../results/metrics_rules.json)):

| Metric | dev | test | hard |
|---|---|---|---|
| Reports with every field correct | 19 / 20 | 17 / 20 | 1 / 12 |
| Gift-signal accuracy | 100% | 100% | 33% |
| Next-step accuracy | 100% | 100% | 58% |
| Sentiment accuracy | 95% | 90% | 17% |
| Interests F1 | 1.00 | 0.98 | 0.40 |
| Sensitive-note recall | 100% | 100% | 33% |
| Routed to human review | 15 | 16 | 12 |
| Errors that skipped human review | 0 | 0 | 0 |

**What this shows:** Keyword rules are nearly perfect on phrasing they were written for, and they break
down on natural, indirect language. In every split, the review rules held all imperfect records for a
person, so no wrong record went straight to the database. The catch is that on the hard split all 12
records went to review. With rules alone, the reviewer does most of the work on real-world notes.

**Claude engine** (`claude-opus-5-5` at low effort, from [`results/metrics_claude.json`](../results/metrics_claude.json)):

| Metric | dev | test | hard |
|---|---|---|---|
| Reports with every field correct | 17 / 20 | 15 / 20 | 2 / 12 |
| Gift-signal accuracy | 100% | 95% | 83% |
| Next-step accuracy | 100% | 100% | 83% |
| Sentiment accuracy | 95% | 90% | 83% |
| Interests F1 | 0.98 | 0.96 | 0.96 |
| Sensitive-note recall | 100% | 100% | 100% |
| Routed to human review | 14 | 14 | 10 |
| Errors that skipped human review | 0 | 0 | **2** |

> **Note:** These Claude numbers come from a run made *before* the 2026-12-20 review-policy update
> described in the change log below. That update added a `mentoring` interest, which relabeled one dev note, and new
> cue-gap review rules that apply to both engines. The Claude dev interests score and every Claude
> "routed to review" and "skipped review" count may differ on a re-run. They have not been re-measured.

One run of all 52 notes made 52 API calls, used 102,483 input and 7,280 output tokens, and took 91
seconds. It cost about **$0.55** in API credit (measured from the account balance).

**Rules vs. Claude, honestly:**
- **Phrasing the rules were written for (dev and test):** the free rules engine is as good or better,
  with 36/40 fully correct for rules and 32/40 for Claude.
- **Indirect phrasing (hard split):** Claude reads it far better at the field level. Gift signal is
  83% vs 33%, sentiment 83% vs 17%, and interests F1 0.96 vs 0.40. But it was fully correct on only
  2 of 12 notes, because one or two fields per note were still off.
- **Review routing:** Claude sent fewer hard notes to review (10 vs 12). Two of the records it let
  through had errors, while the rules engine sent every imperfect record to a person. A more fluent
  model does not remove the need for review. It makes a tuned review policy *more* important.

A sensible next step would be to tighten the review rules for Claude mode, for example by always
reviewing gift signals and sensitive flags, or by combining both engines and flagging disagreements.
This has not been built or measured.

## Change log: stricter review (2026-12-20)

A note typed into the live app ("...may revisit a gift next spring. Follow up in March.") came
back from the rules engine with an empty gift signal, next step and follow-up date, and **no review
flag**. That is the worst failure for this tool: a wrong record that looks clean. The fixes:

- **Cue-gap review rules (all engines):** if a note contains follow-up language, gift language
  (gift, give, donate, pledge, revisit) or vague timing ("next spring") but the matching field is
  empty, the record goes to a person.
- **New rules:** "follow up in March" resolves to the 1st of that month, there is a new `mentoring`
  interest, and soft phrases like "may revisit a gift" count as exploratory.
- These were written from the live note and the dev split only. No rule was tuned on the test or
  hard notes. On a re-run, field accuracy was unchanged on every split, and review load rose
  (dev 13 to 15, test 15 to 16, hard stayed at 12). The live note has a regression test in
  `tests/test_cue_gaps.py`.

## Project layout

```
app.py                         Streamlit UI: process, review queue, approved records, evaluation
contact_assistant/
  config.py                    settings from environment variables
  logging_setup.py             JSON structured logging
  schema.py                    Pydantic models and controlled vocabularies
  redact.py                    PII redaction
  rules_engine.py              free extraction engine
  claude_engine.py             optional Claude engine (structured outputs)
  dates.py                     follow-up date resolution
  pipeline.py                  redact -> extract -> validate -> review routing
  store.py                     SQLite/Postgres storage, append-only audit log
  airtable_sync.py             optional Airtable upsert with retries
scripts/build_dataset.py       synthetic notes and hand-written gold labels
scripts/evaluate.py            per-field accuracy, F1, review routing
docs/requirements.md           business and functional requirements, test plan
tests/                         pytest suite
Dockerfile, docker-compose.yml, .github/workflows/ci.yml, .env.example
```
