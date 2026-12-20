from contact_assistant.redact import redact


def test_removes_email_phone_address_and_name():
    text = "Met Margaret Chen at 42 Elm Street. Margaret's email is mchen@example.com, phone 203-555-0142."
    out = redact(text, ["Margaret Chen"])
    assert "Margaret" not in out and "Chen" not in out
    assert "example.com" not in out and "555" not in out and "Elm Street" not in out
    assert "[NAME]'s email" in out


def test_leaves_years_and_dates_alone():
    out = redact("Class of 1994, follow up 2026-04-02.", [])
    assert "1994" in out and "2026-04-02" in out
