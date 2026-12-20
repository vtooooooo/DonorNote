# Advancement Contact Report Assistant

A small AI-enabled business application for a university advancement office. Gift officers write
free-text **contact reports** after they talk with alumni and donors. This tool turns each note into a
structured, validated record (interests, school, class year, sentiment, gift signal, next step,
follow-up date, sensitivity flag). It holds anything risky for a **human reviewer**, and saves only
approved records to a database with an append-only audit log.

> **All data in this repository is synthetic.** The 52 contact reports, names and contact details were
> written for this project. They are not real people or real Yale records. See [`data/README.md`](data/README.md).

## Why it exists

Contact reports are where relationship knowledge lives. In free text, though, they are hard to report
on, easy to miss follow-ups in, and risky to share, because they contain personal details. The goal is to
show how an advancement systems team could add AI to this workflow **responsibly**:

- **Privacy first.** Names, emails, phone numbers and street addresses are redacted *before* any engine
  sees the text, so nothing identifying is sent to an API.
- **Validated output.** Every engine must return the same Pydantic schema with controlled vocabularies.
  Invalid output is never saved.
- **Human oversight.** Records are held for review when confidence is low, the note is sensitive
  (bereavement, health, hardship, do-not-contact), the donor is gift-ready, or a next step has no date.
- **Auditability.** Approvals, edits and rejections are written to an append-only SQLite audit log.
  Database triggers block updates and deletes.

## How it works

```mermaid
flowchart LR
    A[Gift officer note] --> B[Redact PII]
    B --> C{Engine}
    C -->|default, free| D[Rules engine<br/>regex + lexicons]
    C -->|optional, API key| E[Claude<br/>structured output]
    D --> F[Pydantic validation]
    E --> F
    F --> G{Review rules}
    G -->|flagged| H[Human review queue<br/>edit / approve / reject]
    G -->|clean| I[Reviewer bulk-approves]
    H --> J[(SQLite + audit log)]
    I --> J
    J --> K[CSV export / reporting]
```

Two interchangeable engines:

| Engine | Cost | When it is used |
|---|---|---|
| **Rules** (default) | Free and offline | Always available. Transparent keyword and regex rules. |
| **Claude** (optional) | Pay-per-use API | Only when `ANTHROPIC_API_KEY` is set. Uses structured outputs into the same schema. |

## Quick start

```bash
pip install -r requirements.txt
streamlit run app.py              # free rules mode
pytest -q                         # 17 tests, including a headless UI test
python scripts/evaluate.py --engine rules
```

Optional Claude mode (never commit your key):

```bash
export ANTHROPIC_API_KEY=...      # or put it in .env / Streamlit secrets, which are git-ignored
streamlit run app.py              # "Claude" now appears in the engine picker
python scripts/evaluate.py --engine claude
```

The default model is `claude-opus-5-5` at low effort. Set `CLAUDE_MODEL` to try another model. One full
evaluation run is 52 short requests. That is an estimated cost of about a dollar, not a measured one.

## Results (synthetic data)

The gold labels were written by hand. The dataset has three splits:

- **dev (20):** notes used while writing the rules.
- **test (20):** written alongside the dev notes by the same author. This is in-distribution, so the
  rules' scores here are optimistic.
- **hard (12):** written *after* the rules were frozen, with indirect phrasing ("she hinted she'd like
  to do something for the team", "draft something she can show her accountant"). The rules were not
  changed after seeing these notes.

**Rules engine** (from [`results/metrics_rules.json`](results/metrics_rules.json)):

| Metric | dev | test | hard |
|---|---|---|---|
| Reports with every field correct | 19 / 20 | 17 / 20 | 1 / 12 |
| Gift-signal accuracy | 100% | 100% | 33% |
| Next-step accuracy | 100% | 100% | 58% |
| Sentiment accuracy | 95% | 90% | 17% |
| Interests F1 | 1.00 | 0.98 | 0.40 |
| Sensitive-note recall | 100% | 100% | 33% |
| Errors that skipped human review | 0 | 0 | 0 |

**What this shows:** Keyword rules are nearly perfect on phrasing they were written for, and they break
down on natural, indirect language. In every split, the review rules held all imperfect records for a
person, so no wrong record went straight to the database. The catch is that on the hard split all 12
records went to review. With rules alone, the reviewer does most of the work on real-world notes.

**Claude engine:** _TODO. Run `python scripts/evaluate.py --engine claude` and fill in this table from
`results/metrics_claude.json`. No Claude numbers are reported until that run happens._

| Metric | dev | test | hard |
|---|---|---|---|
| Reports with every field correct | TODO | TODO | TODO |
| Gift-signal accuracy | TODO | TODO | TODO |
| Errors that skipped human review | TODO | TODO | TODO |

## Limitations

- Synthetic notes written by one person do not capture the range of real gift-officer writing.
- The rules engine's confidence score is a simple count of matched cues, not a calibrated probability.
- Redaction relies on patterns and the known constituent name. It can miss nicknames or family names
  that are not in the record ("Tom" for "Thomas").
- This is not connected to a real CRM (such as Blackbaud CRM or Salesforce). CSV export is the
  integration point.

## Project layout

```
app.py                         Streamlit UI: process, review queue, approved records, evaluation
contact_assistant/
  schema.py                    Pydantic models and controlled vocabularies
  redact.py                    PII redaction
  rules_engine.py              free extraction engine
  claude_engine.py             optional Claude engine (structured outputs)
  dates.py                     follow-up date resolution
  pipeline.py                  redact -> extract -> validate -> review routing
  store.py                     SQLite storage and append-only audit log
scripts/build_dataset.py       synthetic notes and hand-written gold labels
scripts/evaluate.py            per-field accuracy, F1, review routing
docs/requirements.md           business and functional requirements, test plan
tests/                         pytest suite (unit, mocked API, headless UI)
```
