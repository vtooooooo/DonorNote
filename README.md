# DonorNote

**Advancement Contact Report Assistant**

[![CI](https://github.com/vtooooooo/DonorNote/actions/workflows/ci.yml/badge.svg)](https://github.com/vtooooooo/DonorNote/actions/workflows/ci.yml)

DonorNote turns a gift officer's free-text notes about alumni and donors into clean, structured
records. It removes personal details before any AI sees the text, and it lets a person approve every
record before it is saved.

> **Synthetic data, production-style build.** All 52 notes, names, emails and IDs in this repo are
> made up. DonorNote is built the way a small internal tool would be shipped (Docker, CI, Postgres,
> config through environment variables), but it has **not** been used in production or with real donor data.

## The problem it solves

After every conversation with an alum or donor, a gift officer writes a **contact report**: who
they met, what the person cares about, whether they might give, and what happens next. These notes
hold an advancement office's relationship knowledge, but as free text they cause three problems:

1. **They're hard to report on.** "She lit up talking about financial aid" doesn't show up in a dashboard.
2. **Follow-ups get lost.** "Follow up in two weeks" sits buried in a paragraph.
3. **They're risky to share.** They contain names, emails, phone numbers and sensitive life events.

DonorNote extracts the fields an office actually uses (interests, school, class year, sentiment,
gift signal, next step, follow-up date, sensitivity flag). It protects privacy along the way and keeps
a human in charge of what gets saved.

## Architecture

```mermaid
flowchart LR
    subgraph App["DonorNote (Streamlit app in Docker)"]
        A[Gift officer note] --> B[Redact personal details]
        ID[Constituent ID<br/>e.g. CON-1042] -.->|separate field,<br/>never sent to AI| H
        B --> C{Extraction engine}
        C -->|default, free| D[Rules engine]
        C -->|optional, API key| E[Claude API]
        D --> F[Validate against schema]
        E --> F
        F --> G{Review rules}
        G -->|risky or unclear| H[Human review queue<br/>edit / approve / reject]
        G -->|clean| I[Reviewer approves]
    end
    H --> J[(SQLite or Postgres)]
    I --> J
    J -->|optional| K[Airtable]
    J --> L[CSV export]
```

**Stack:** Python, Streamlit, Pydantic, SQLAlchemy (SQLite or Postgres), the Claude API (optional),
the Airtable API (optional), Docker and docker-compose, and GitHub Actions CI (lint, tests against
Postgres on Python 3.11 to 3.13, Docker smoke test).

A record goes to the **review queue** when the engine is unsure, the note is sensitive (bereavement,
illness, hardship, a do-not-contact request), the donor seems ready to give, a next step has no date,
or the note mentions a follow-up or a gift but the matching field came back empty.

## Database design

```mermaid
erDiagram
    contact_reports ||--o{ audit_log : "report_id"
    contact_reports {
        string report_id PK
        string constituent_id "optional, CON-1042"
        string meeting_date
        string officer
        text   redacted_note "never the raw note"
        string interests
        string school
        int    class_year
        string sentiment
        string gift_signal
        string next_step
        string follow_up_date
        bool   sensitive
        text   summary
        string engine "rules or claude"
        string approved_by
        string approved_at
        string airtable_record_id
    }
    audit_log {
        int    id PK
        string at
        string report_id
        string reviewer
        string action "approved, rejected, synced"
        text   detail "which fields were edited"
    }
```

- **contact_reports** holds only approved records, and only the redacted note text.
- **audit_log** records every approval, edit, rejection and sync, linked by `report_id`. It is
  **append-only**: database triggers on both SQLite and Postgres block any update or delete, even from
  direct SQL.
- Existing databases are upgraded automatically on startup when a column is added.

## How people use it, and why it helps

| Who | What they do | Benefit |
|---|---|---|
| **Gift officer** | Pastes a note and, optionally, a constituent ID | No more filling in CRM fields by hand. Follow-up dates are pulled out automatically. |
| **Reviewer** (prospect research or advancement services) | Works through the review queue, fixes any field, then approves or rejects | Their time goes to the records that need a person, and every decision is logged. |
| **Manager** | Downloads approved records as CSV or views them in Airtable | Sees interests, gift readiness and overdue follow-ups across the portfolio. |
| **University** | Runs it free with rules, or adds AI with an API key | Donor privacy is protected, there's an audit trail, and AI is optional rather than required. |

## How redaction works

Redaction runs **before** any engine sees the note, so nothing identifying is sent to an AI service
or stored in the database.

| Found in the note | Replaced with | How it is detected |
|---|---|---|
| Email address | `[EMAIL]` | Email pattern |
| Phone number | `[PHONE]` | US phone formats |
| Street address | `[ADDRESS]` | House number plus Street, Ave, Road and similar |
| The constituent's name | `[NAME]` | The name typed in the name box: full name and each part |
| Constituent ID typed into the note | `[CONSTITUENT_ID]` | `CON-` plus 4 to 8 digits |

Example:

```
Before: Met Jane Doe (CON-1042) at 42 Elm Street. Jane's email is jdoe@example.com, phone 203-555-0199. Her husband Tom joined us.
After:  Met [NAME] ([CONSTITUENT_ID]) at [ADDRESS]. [NAME]'s email is [EMAIL], phone [PHONE]. Her husband Tom joined us.
```

**Limits, honestly:** Redaction only knows the names typed into the name box. Other people mentioned
in the note ("Tom" above), nicknames and unusual address or phone formats can slip through. A real
deployment would add a named-entity model and pull family names from the CRM.

The **constituent ID** is kept separate on purpose. It is stored with the record, shown to
reviewers, exported and synced, so you can tell whose record it is. It is never sent to an AI engine
and never written to logs.

## Results (synthetic data)

Both engines were scored against 52 hand-labeled notes. The 12 "hard" notes use indirect phrasing
and were written after the rules were frozen.

| | Rules (free) | Claude (about $0.55 per run) |
|---|---|---|
| Notes fully correct, familiar phrasing (40) | 36 | 32 |
| Notes fully correct, indirect phrasing (12) | 1 | 2 |
| Gift-signal accuracy, indirect phrasing | 33% | 83% |
| Wrong records that skipped human review (all 52) | 0 | 2 |

**What it means:** Free rules handle familiar phrasing well. Claude reads indirect language far
better, but it still makes mistakes. Human review stays essential either way. The Claude run came
before a later tightening of the review rules and has not been re-measured since. Full tables,
methods and caveats are in [docs/DETAILS.md](docs/DETAILS.md).

## Run it

```bash
pip install -r requirements-dev.txt
streamlit run app.py                 # free rules mode, SQLite
pytest -q                            # test suite
docker compose up --build            # full stack with Postgres at http://localhost:8501
```

To enable Claude, set `ANTHROPIC_API_KEY` (never commit it). For Airtable, set `AIRTABLE_TOKEN` and
`AIRTABLE_BASE_ID`. All settings are listed in [docs/DETAILS.md](docs/DETAILS.md#configuration).

## Limitations

- The notes were written by one person, so they don't capture the range of real gift-officer writing.
- Redaction is pattern-based and can miss names that weren't typed into the name box.
- There's no login. A real deployment would sit behind the university's single sign-on.
- It isn't connected to a real CRM. CSV export and the optional Airtable sync are the integration points.
- The live Airtable sync and a hosted demo haven't been tested yet. See the
  [launch checklist](docs/DETAILS.md#launch-checklist).

More detail: [technical details, full results and change log](docs/DETAILS.md) ·
[requirements and test plan](docs/requirements.md) · [about the synthetic data](data/README.md)
