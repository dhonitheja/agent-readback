import pytest

from examples.healthcare.replay import render, simulate


@pytest.mark.parametrize("case,status,count", [
    ("ok", "verified", 1),
    ("wrong_time", "failed", 1),
    ("wrong_practitioner", "failed", 1),
    ("duplicate", "failed", 2),
    ("drop", "failed", 0),
    ("offline", "unverified", 0),
])
def test_booking_replay(case, status, count):
    actual, rows, findings = simulate(case)
    assert actual == status
    assert len(rows) == count
    assert bool(findings) == (status != "verified")


def test_replay_page_matches_examples():
    from pathlib import Path

    page = Path(__file__).parents[1] / "docs" / "booking-demo.html"
    assert page.read_text(encoding="utf-8") == render()
