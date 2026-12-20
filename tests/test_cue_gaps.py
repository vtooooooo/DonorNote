"""Regression tests from a note typed into the live app (2026-12-20) that was wrongly left unflagged."""
from datetime import date

from contact_assistant.dates import find_follow_up
from contact_assistant.pipeline import process
from contact_assistant.rules_engine import cue_gaps, extract
from contact_assistant.schema import ContactReport, ContactReportExtraction

LIVE_NOTE = ("Met Jane Doe, Class of 2008, School of Public Health. Email jdoe@example.com, phone 203-555-0199. "
             "She loves mentoring students and may revisit a gift next spring. Follow up in March.")
MEETING = date(2026, 12, 20)


def test_live_note_is_extracted_better():
    x = extract(LIVE_NOTE, MEETING)
    assert "mentoring" in x.interests
    assert x.gift_signal == "exploratory"
    assert x.follow_up_date == date(2027, 3, 1)
    assert x.school == "School of Public Health" and x.class_year == 2008


def test_live_note_goes_to_human_review():
    res = process(ContactReport(report_id="LIVE-1", constituent_name="Jane Doe", meeting_date=MEETING,
                                officer="o", note=LIVE_NOTE))
    assert res.needs_review
    assert "follow-up mentioned but no next step was extracted" in res.review_reasons
    assert "Jane" not in res.redacted_note and "example.com" not in res.redacted_note


def test_cue_gaps_catch_empty_fields():
    empty = ContactReportExtraction(confidence=0.9)
    gaps = cue_gaps("She may revisit a gift next spring. Follow up later.", empty)
    assert "gift language found but no gift signal was set" in gaps
    assert "follow-up mentioned but no date was extracted" in gaps
    assert "follow-up mentioned but no next step was extracted" in gaps
    assert "vague timing (e.g. 'next spring'): set a date" in gaps


def test_no_gaps_when_fields_are_filled_or_contact_is_restricted():
    filled = ContactReportExtraction(gift_signal="exploratory", next_step="meeting",
                                     follow_up_date=date(2027, 3, 1), confidence=0.9)
    assert cue_gaps("She may revisit a gift. Follow up in March.", filled) == []
    assert cue_gaps("Do not contact. No follow-up.", ContactReportExtraction(confidence=0.9, follow_up_date=date(2027, 1, 1))) == []


def test_month_only_follow_ups():
    assert find_follow_up("Follow up in March.", MEETING) == date(2027, 3, 1)
    assert find_follow_up("Check in again in June.", date(2026, 3, 5)) == date(2026, 6, 1)
    assert find_follow_up("Her husband passed away in January.", date(2026, 3, 5)) is None  # no follow-up verb
    assert find_follow_up("Follow up on March 16.", date(2026, 3, 2)) == date(2026, 3, 16)  # day still wins
