"""Data structures and validation rules for a structured contact report."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# Controlled vocabularies keep the data consistent for reporting.
INTERESTS = (
    "financial_aid",
    "athletics",
    "arts",
    "research",
    "global_programs",
    "sustainability",
    "medicine_health",
    "entrepreneurship",
    "library",
    "reunion_events",
    "mentoring",
)
SCHOOLS = (
    "Yale College",
    "School of Management",
    "School of Medicine",
    "Law School",
    "School of the Environment",
    "School of Engineering & Applied Science",
    "School of Art",
    "School of Music",
    "School of Public Health",
    "Divinity School",
)
GiftSignal = Literal["none", "exploratory", "ready", "declined"]
NextStep = Literal["meeting", "proposal", "event_invite", "stewardship_call", "none"]
Sentiment = Literal["positive", "neutral", "negative"]
Interest = Literal[INTERESTS]  # type: ignore[valid-type]
School = Literal[SCHOOLS]  # type: ignore[valid-type]


class ContactReportExtraction(BaseModel):
    """Fields pulled from one contact report. Every engine must return this shape."""

    interests: list[Interest] = Field(default_factory=list, description="Philanthropic or engagement interests mentioned.")
    school: School | None = Field(None, description="Yale school the constituent is affiliated with, if stated.")
    class_year: int | None = Field(None, description="Graduation year, if stated (e.g. 1998).")
    sentiment: Sentiment = Field("neutral", description="Constituent's overall tone toward Yale in this interaction.")
    gift_signal: GiftSignal = Field("none", description="none, exploratory (open to discussing), ready (asked for a proposal/ready to commit), declined.")
    next_step: NextStep = Field("none", description="The agreed next action.")
    follow_up_date: date | None = Field(None, description="Agreed follow-up date, resolved against the meeting date.")
    sensitive: bool = Field(False, description="True if the note mentions health, bereavement, family hardship, or a do-not-contact request.")
    summary: str = Field("", description="One-sentence neutral summary, no personal identifiers.")
    confidence: float = Field(0.0, ge=0.0, le=1.0, description="Engine's confidence in the extraction, 0 to 1.")

    @field_validator("interests")
    @classmethod
    def dedupe_interests(cls, v: list[str]) -> list[str]:
        return sorted(set(v))

    @field_validator("class_year")
    @classmethod
    def plausible_year(cls, v: int | None) -> int | None:
        if v is not None and not (1940 <= v <= 2030):
            raise ValueError(f"class_year {v} is outside the plausible range 1940-2030")
        return v


CONSTITUENT_ID_PATTERN = r"^CON-\d{4,8}$"


class ContactReport(BaseModel):
    """Raw input: one gift officer's note about one interaction."""

    report_id: str
    constituent_id: str | None = Field(
        None, pattern=CONSTITUENT_ID_PATTERN,
        description="CRM identifier such as CON-1042. Stored with the record; never sent to an AI engine or logged.")
    constituent_name: str
    meeting_date: date
    officer: str
    note: str

    @field_validator("constituent_id", mode="before")
    @classmethod
    def normalize_id(cls, v):
        if v is None:
            return None
        v = str(v).strip().upper()
        return v or None
