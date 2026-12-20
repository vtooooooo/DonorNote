"""Smoke test of the Streamlit UI using Streamlit's headless AppTest."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_process_review_and_approve(tmp_path, monkeypatch):
    monkeypatch.setenv("CONTACT_DB", str(tmp_path / "app.db"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    at.selectbox[0].set_value("dev").run()
    at.button[0].click().run()  # process 20 dev reports with the rules engine
    assert "Done" in at.success[0].value
    held = at.metric[0].value
    assert int(held) > 0
    approve_clean = [b for b in at.button if b.label.startswith("Approve") and "unflagged" in b.label]
    if approve_clean:
        approve_clean[0].click().run()
    assert not at.exception
