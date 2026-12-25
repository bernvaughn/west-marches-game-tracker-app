"""The last-session card reads every table's recap."""

from datetime import UTC

import pytest
from django.template.loader import render_to_string
from django.utils import timezone

from accounts.models import Club, Membership, User
from play_sessions import last_session
from play_sessions.models import PlaySession, SessionTable
from play_sessions.tables import default_table, table_recaps
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U996")]


@pytest.fixture
def setup():
    club = Club.objects.create(name="C", slug="c", timezone="UTC")
    user = User.objects.create_user(email="p@x.com", password="pw", display_name="P")
    member = Membership.objects.create(user=user, club=club)
    char = Character.objects.create(name="Aria", club=club, owner=member)
    gm = User.objects.create_user(email="g@x.com", password="pw", display_name="Guest GM")
    session = PlaySession.objects.create(
        club=club,
        title="S",
        starts_at=timezone.datetime(2024, 5, 15, 18, 0, tzinfo=UTC),
        recap="Club recap.",
        gm_notes="SECRET NOTE",
    )
    now = timezone.datetime(2024, 6, 1, tzinfo=UTC)
    return club, member, char, gm, session, now


def _card(club, member, char, now):
    ctx = last_session.build(club, member, char, now)
    return ctx, render_to_string(
        "play_sessions/_dashboard_last_session.html",
        {"provider_context": {"last_session": ctx, "club": club}, "club": club},
    )


def test_two_tables_in_order_with_gm_names(setup):
    club, member, char, gm, session, now = setup
    SessionTable.objects.create(session=session, gm=gm, recap="Second recap.")
    ctx, html = _card(club, member, char, now)
    recaps = ctx["session"]["recaps"]
    assert [r["text"] for r in recaps] == ["Club recap.", "Second recap."]
    assert recaps[1]["gm_name"] == "Guest GM"
    assert html.index("Club recap.") < html.index("Second recap.")
    assert "Guest GM&#x27;s table" in html
    assert "SECRET NOTE" not in html


def test_one_table_is_unchanged(setup):
    club, member, char, _gm, session, now = setup
    ctx, html = _card(club, member, char, now)
    assert ctx["session"]["recap"] == "Club recap."
    assert "Club recap." in html
    assert "h6 mb-1" not in html


def test_blank_table_recap_is_skipped(setup):
    club, _member, _char, gm, session, _now = setup
    SessionTable.objects.create(session=session, gm=gm, recap="   ")
    assert [r["text"] for r in table_recaps(session)] == ["Club recap."]


def test_default_table_recap_used_when_session_recap_blank(setup):
    _club, _member, _char, _gm, session, _now = setup
    session.recap = ""
    session.save()
    table = default_table(session)
    table.recap = "On the table."
    table.save()
    assert [r["text"] for r in table_recaps(session)] == ["On the table."]


def test_only_non_club_table_recap_is_shown(setup):
    club, member, char, gm, session, now = setup
    session.recap = ""
    session.save()
    SessionTable.objects.create(session=session, gm=gm, recap="Only the guest wrote.")
    _ctx, html = _card(club, member, char, now)
    assert "Only the guest wrote." in html
    assert "Guest GM" in html
    assert "No recap yet" not in html
