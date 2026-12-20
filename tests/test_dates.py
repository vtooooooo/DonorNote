from datetime import date

from contact_assistant.dates import find_follow_up

BASE = date(2026, 4, 6)  # a Monday


def test_explicit_formats():
    assert find_follow_up("Follow up on April 22.", BASE) == date(2026, 4, 22)
    assert find_follow_up("Meet on 2026-05-01.", BASE) == date(2026, 5, 1)
    assert find_follow_up("Agreed to meet on 4/8/2026.", BASE) == date(2026, 4, 8)


def test_relative_phrases():
    assert find_follow_up("Call in two weeks.", BASE) == date(2026, 4, 20)
    assert find_follow_up("Check in again in three months.", BASE) == date(2026, 7, 6)
    assert find_follow_up("Send a proposal by Friday.", BASE) == date(2026, 4, 10)
    assert find_follow_up("Set up a meeting next week.", BASE) == date(2026, 4, 13)


def test_ignores_past_and_vague_dates():
    assert find_follow_up("Her husband passed away in January.", BASE) is None
    assert find_follow_up("Meet again next month or in the fall.", BASE) is None
    assert find_follow_up("We met on March 2, 2026.", BASE) is None
