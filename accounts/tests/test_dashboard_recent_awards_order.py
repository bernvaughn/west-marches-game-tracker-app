"""Tests for latest awards ordering by time of recording (story U135)."""

from datetime import timedelta

import pytest
from django.utils import timezone
from django.utils.formats import date_format

from accounts.tests.test_dashboard_progress import _award_ledger, _dashboard
from downtime.models import DowntimePointEntry


@pytest.mark.django_db
@pytest.mark.story("U135")
def test_wrap_up_recorded_late_outranks_older_date(club, player, character, item, login):
    """A wrap-up reward dated two days ago, recorded after an award dated
    yesterday, shows first because it was recorded more recently."""
    today = timezone.localdate()
    _award_ledger(
        character, None, "award", coins=100, note="Earlier award", date=today - timedelta(days=1)
    )
    _award_ledger(
        character,
        None,
        "award",
        coins=4500,
        note="Wrap-up: The Drowned Mill",
        date=today - timedelta(days=2),
    )

    c = login(player)
    resp = _dashboard(c, club.slug)
    assert resp.status_code == 200
    notes = [a["note"] for a in resp.context["recent_awards"]]
    assert notes[0] == "Wrap-up: The Drowned Mill"
    assert notes[1] == "Earlier award"
    # Each row still shows its own entry date.
    assert resp.context["recent_awards"][0]["date"] == today - timedelta(days=2)
    assert resp.context["recent_awards"][1]["date"] == today - timedelta(days=1)


@pytest.mark.django_db
@pytest.mark.story("U135")
def test_recording_order_newest_first(club, player, character, item, login):
    """A downtime point award and a ledger award recorded at different times
    show in the order of recording, newest first."""
    today = timezone.localdate()
    _award_ledger(character, None, "award", coins=100, note="Ledger award", date=today)
    DowntimePointEntry.objects.create(
        character=character,
        delta=1,
        kind="award",
        note="Downtime award",
        date=today,
    )

    c = login(player)
    resp = _dashboard(c, club.slug)
    assert resp.status_code == 200
    notes = [a["note"] for a in resp.context["recent_awards"]]
    assert notes[0] == "Downtime award"
    assert notes[1] == "Ledger award"


@pytest.mark.django_db
@pytest.mark.story("U135")
def test_card_shows_two_rows_each_with_own_date(club, player, character, item, login):
    """With three awards, the card shows two rows, each showing its own entry date."""
    today = timezone.localdate()
    _award_ledger(character, None, "award", coins=10, note="Oldest", date=today - timedelta(days=3))
    _award_ledger(character, None, "award", coins=20, note="Middle", date=today - timedelta(days=2))
    _award_ledger(character, None, "award", coins=30, note="Newest", date=today - timedelta(days=1))

    c = login(player)
    resp = _dashboard(c, club.slug)
    assert resp.status_code == 200
    notes = [a["note"] for a in resp.context["recent_awards"]]
    assert notes[0] == "Newest"
    assert notes[1] == "Middle"
    # The card renders only the two newest rows.
    html = resp.content.decode()
    assert "Newest" in html
    assert "Middle" in html
    assert "Oldest" not in html
    # Each rendered row shows its own entry date.
    assert date_format(today - timedelta(days=1), "j M Y") in html
    assert date_format(today - timedelta(days=2), "j M Y") in html
