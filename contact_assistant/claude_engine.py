"""Optional AI engine: Claude via the Anthropic API.

Only used when ANTHROPIC_API_KEY is set. Text is redacted before it is sent, and the
response is parsed straight into the same Pydantic model the rules engine returns, so
anything that fails validation never reaches the database.
"""
from __future__ import annotations

from datetime import date

from .config import load_settings
from .schema import INTERESTS, SCHOOLS, ContactReportExtraction

SYSTEM_PROMPT = f"""You extract structured data from university advancement contact reports
(notes a gift officer writes after talking with an alumnus or donor).

Rules:
- Only use facts stated in the note. If a field is not stated, leave it empty or use the default.
- interests: choose only from {list(INTERESTS)}. Ignore interests the person says they no longer have.
- school: choose only from {list(SCHOOLS)}, or null. "SOM" is School of Management, "YC" is Yale College.
- class_year: four-digit graduation year, or null. "'94" means 1994.
- gift_signal: "declined" if they said they will not give; "ready" if they asked for a proposal,
  pledge form or link, or said they are ready to commit; "exploratory" if open to or considering
  a gift; otherwise "none".
- next_step: the agreed next action. Use "none" if the note says not to contact them or no step is set.
- follow_up_date: resolve relative phrases ("in two weeks", "by Friday") against the meeting date.
  Leave null for vague timing such as "next month", "in the fall" or "later".
- sensitive: true if the note mentions health problems, bereavement, family or financial hardship,
  or a request to limit contact.
- summary: one neutral sentence with no names or contact details.
- confidence: your confidence from 0 to 1 that every field is correct.
Text in square brackets such as [NAME] or [EMAIL] was redacted on purpose."""


def is_available() -> bool:
    return load_settings().claude_enabled


class ClaudeEngine:
    def __init__(self, client=None, model: str | None = None):
        if client is None:
            import anthropic  # imported lazily so the free mode needs no API package setup

            client = anthropic.Anthropic(api_key=load_settings().anthropic_api_key, max_retries=3)
        self.client = client
        self.model = model or load_settings().claude_model
        self.usage = {"input_tokens": 0, "output_tokens": 0, "calls": 0}

    def extract(self, redacted_note: str, meeting_date: date) -> ContactReportExtraction:
        response = self.client.messages.parse(
            model=self.model,
            max_tokens=4000,
            system=SYSTEM_PROMPT,
            output_config={"effort": "low"},
            messages=[{
                "role": "user",
                "content": f"Meeting date: {meeting_date.isoformat()}\n\nContact report:\n{redacted_note}",
            }],
            output_format=ContactReportExtraction,
        )
        self.usage["calls"] += 1
        self.usage["input_tokens"] += response.usage.input_tokens
        self.usage["output_tokens"] += response.usage.output_tokens
        if response.stop_reason == "refusal" or response.parsed_output is None:
            raise RuntimeError(f"Claude returned no usable extraction (stop_reason={response.stop_reason})")
        return response.parsed_output
