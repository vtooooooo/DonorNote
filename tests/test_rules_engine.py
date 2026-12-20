from datetime import date

from contact_assistant.rules_engine import extract

D = date(2026, 3, 16)


def test_negated_interest_is_dropped():
    x = extract("He is not interested in athletics anymore and prefers the art gallery.", D)
    assert x.interests == ["arts"]


def test_school_and_year():
    x = extract("Phone call with David, SOM class of 2009.", D)
    assert x.school == "School of Management" and x.class_year == 2009
    assert extract("Margaret ('94, Yale College) said hello.", D).class_year == 1994


def test_gift_signals():
    assert extract("She asked us to send a scholarship proposal.", D).gift_signal == "ready"
    assert extract("He will not be giving this year.", D).gift_signal == "declined"
    assert extract("Not ready to give; open to learning more.", D).gift_signal == "exploratory"


def test_do_not_contact_wins():
    x = extract("He asked that we stop calling him. Will call him next week.", D)
    assert x.next_step == "none" and x.sensitive


def test_confidence_in_range():
    x = extract("Brief call. Nothing noted.", D)
    assert 0.0 <= x.confidence < 0.7
