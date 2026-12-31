"""Tests for the one-screen wrap-up view."""

from datetime import UTC, datetime

import pytest
from django.urls import reverse

from accounts.models import Membership
from core.once import DUPLICATE_MESSAGE
from items.models import Item
from ledger.models import LootParcel, LootParcelLine
from map.models import HexMap as Map
from map.models import Location, LocationCredit, Tile
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance, SessionWrapup
from play_sessions.wrapup_forms import give_sentence
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U576")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def cast(club, session, player, other_player):
    """Two yes members, one character each."""
    chars = []
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)
        chars.append(char)
    return chars


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


def post_data(cast, **extra):
    a, b = cast
    data = {
        "once_token": "tok1",
        f"c{a.pk}-played": "on",
        f"c{b.pk}-played": "on",
        "recap": "We won.",
    }
    for pk in (a.pk, b.pk):
        data[f"items_{pk}-TOTAL_FORMS"] = "2"
        data[f"items_{pk}-INITIAL_FORMS"] = "0"
        data[f"items_{pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{pk}-MAX_NUM_FORMS"] = "20"
    data.update(extra)
    return data


def test_access(login, url, game_master, club_admin, player, other_club):
    assert login(game_master).get(url).status_code == 200
    assert login(club_admin).get(url).status_code == 200
    assert login(player).get(url).status_code == 403


def test_other_club_session_404(login, game_master, club, other_club):
    other = PlaySession.objects.create(
        club=other_club,
        title="X",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )
    resp = login(game_master).get(reverse("play_sessions:wrapup", args=[club.slug, other.pk]))
    assert resp.status_code == 404


def test_rows_and_preticked(login, game_master, url, cast, session):
    SessionAttendance.objects.filter(character=cast[1]).update(played=False)
    resp = login(game_master).get(url)
    rows = resp.context["form"].rows
    assert {r.character.name for r in rows} == {"Aria", "Bram"}
    by_name = {r.character.name: r for r in rows}
    assert by_name["Aria"].played.value() is True
    assert not by_name["Bram"].played.value()


def test_one_post_saves_everything(login, game_master, url, cast, session, club):
    a, b = cast
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    data = post_data(
        cast,
        **{
            f"c{a.pk}-coins_gp": "5",
            f"items_{a.pk}-0-item": str(sword.pk),
            f"items_{a.pk}-0-quantity": "1",
            f"c{a.pk}-xp": "100",
            f"c{a.pk}-points": "2",
        },
    )
    resp = login(game_master).post(url, data)
    assert resp.status_code == 302 and resp.url.startswith(url)
    session.refresh_from_db()
    assert session.recap == "We won."
    assert SessionAttendance.objects.filter(session=session, played=True).count() == 2
    wrapup = SessionWrapup.objects.get(session=session)
    a.refresh_from_db()
    assert a.xp == 100
    assert wrapup.ledger_entries.count() == 1
    assert wrapup.point_entries.count() == 1
    assert wrapup.xp_awards.count() == 1


def test_party_values_and_unticked(login, game_master, url, cast, session):
    a, b = cast
    data = post_data(cast, xp_all="10", **{f"c{b.pk}-xp": "30"})
    del data[f"c{b.pk}-played"]
    data[f"c{a.pk}-xp"] = ""
    login(game_master).post(url, data)
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.xp == 10
    assert not b.xp


def test_party_value_loses_to_row_value(login, game_master, url, cast):
    a, b = cast
    login(game_master).post(url, post_data(cast, xp_all="10", **{f"c{b.pk}-xp": "30"}))
    a.refresh_from_db()
    b.refresh_from_db()
    assert (a.xp, b.xp) == (10, 30)


def test_nobody_ticked_is_refused(login, game_master, url, cast, session):
    data = post_data(cast)
    for c in cast:
        del data[f"c{c.pk}-played"]
    resp = login(game_master).post(url, data)
    assert resp.status_code == 200
    assert "Tick at least one character who played." in resp.content.decode()
    assert not SessionWrapup.objects.exists()


@pytest.mark.story("U577")
def test_same_token_pays_once(login, game_master, url, cast):
    client = login(game_master)
    data = post_data(cast, xp_all="10")
    client.post(url, data)
    resp = client.post(url, data, follow=True)
    assert DUPLICATE_MESSAGE in resp.content.decode()
    assert SessionWrapup.objects.count() == 1
    cast[0].refresh_from_db()
    assert cast[0].xp == 10


@pytest.mark.story("U577")
def test_new_token_shows_summary(login, game_master, url, cast):
    client = login(game_master)
    client.post(url, post_data(cast, xp_all="10"))
    resp = client.post(url, post_data(cast, xp_all="10", once_token="tok2"), follow=True)
    assert "already wrapped up" in resp.content.decode()
    assert SessionWrapup.objects.count() == 1
    assert "summary" in resp.context
    cast[0].refresh_from_db()
    assert cast[0].xp == 10


def test_parcel_fills_every_row(login, game_master, url, cast, club, item):
    parcel = LootParcel.objects.create(club=club, name="Cave", coins=500)
    LootParcelLine.objects.create(parcel=parcel, item=item, quantity=2)
    resp = login(game_master).get(url, {"parcel": parcel.pk})
    html = resp.content.decode()
    assert html.count('value="5"') >= 2
    for row in resp.context["form"].rows:
        assert len(row.formset.forms) == 2


def test_other_club_parcel_404(login, game_master, url, cast, other_club):
    parcel = LootParcel.objects.create(club=other_club, name="Theirs", coins=1)
    assert login(game_master).get(url, {"parcel": parcel.pk}).status_code == 404


def test_points_hint_and_feature_off(login, game_master, url, cast, club):
    from play_sessions.models import SessionSettings

    SessionSettings.objects.create(club=club, award_points=3)
    html = login(game_master).get(url).content.decode()
    assert "Attendance already gives 3 downtime points" in html


def test_downtime_off_hides_points(login, game_master, url, cast, club, club_features_off):
    club_features_off(club, "downtime")
    resp = login(game_master).get(url)
    assert "points_all" not in resp.context["form"].fields


def test_map_off_hides_map_fields(login, game_master, url, cast, club, club_features_off):
    assert "locations" in login(game_master).get(url).context["form"].fields
    club_features_off(club, "map")
    assert "locations" not in login(game_master).get(url).context["form"].fields


# --- Undo (U577) ---


def undo_url(club, session):
    return reverse("play_sessions:wrapup_undo", args=[club.slug, session.pk])


@pytest.fixture
def wrapped(login, game_master, url, cast, session, club):
    a, b = cast
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    data = post_data(
        cast,
        **{
            f"c{a.pk}-coins_gp": "5",
            f"items_{a.pk}-0-item": str(sword.pk),
            f"items_{a.pk}-0-quantity": "1",
            f"c{a.pk}-xp": "100",
            f"c{a.pk}-points": "2",
        },
    )
    client = login(game_master)
    client.post(url, data)
    return client


def _msgs(resp):
    return " ".join(str(m) for m in resp.context["messages"]) if resp.context else ""


@pytest.mark.story("U577")
def test_undo_takes_back_awards_and_keeps_attendance(wrapped, cast, session, club, url):
    from ledger.services import coin_balance

    a = cast[0]
    resp = wrapped.post(undo_url(club, session), {"once_token": "undo1"}, follow=True)
    assert "Wrap-up undone" in _msgs(resp)
    a.refresh_from_db()
    assert not a.xp
    assert coin_balance(a) == 0
    assert SessionWrapup.objects.get(session=session).undone_at is not None
    assert SessionAttendance.objects.filter(session=session, played=True).count() == 2
    session.refresh_from_db()
    assert session.recap == "We won."


@pytest.mark.story("U577")
def test_undo_blocked_when_coins_spent(wrapped, cast, session, club):
    from ledger.models import LedgerEntry
    from ledger.services import Line, record

    a = cast[0]
    record(a, LedgerEntry.Kind.CONSUMED, [Line(coins=-400)], note="spent")
    resp = wrapped.post(undo_url(club, session), {"once_token": "undo2"}, follow=True)
    assert SessionWrapup.objects.get(session=session).undone_at is None
    a.refresh_from_db()
    assert a.xp == 100
    assert "Aria" in _msgs(resp) or "enough" in _msgs(resp)


@pytest.mark.story("U577")
def test_undo_blocked_when_points_spent(wrapped, cast, session, club):
    from downtime.services import award

    a = cast[0]
    award(a, -2, kind="remove", by=None, source="test", club=club)
    resp = wrapped.post(undo_url(club, session), {"once_token": "undo3"}, follow=True)
    assert SessionWrapup.objects.get(session=session).undone_at is None
    a.refresh_from_db()
    assert a.xp == 100
    assert "Aria" in _msgs(resp)


@pytest.mark.story("U577")
def test_undo_blocked_when_item_gone_view(wrapped, cast, session, club):
    """Undo blocked via view when item is gone; message names character and item."""
    from ledger.models import LedgerEntry
    from ledger.services import Line, record

    a = cast[0]
    sword = Item.objects.get(club=club, name="Sword")
    record(a, LedgerEntry.Kind.CONSUMED, [Line(item=sword, quantity=-1)], note="Consumed sword")
    resp = wrapped.post(undo_url(club, session), {"once_token": "undo3"}, follow=True)
    assert resp.status_code == 200
    assert "Aria" in _msgs(resp)
    assert "Sword" in _msgs(resp)
    assert SessionWrapup.objects.get(session=session).undone_at is None
    a.refresh_from_db()
    assert a.xp == 100


@pytest.mark.story("U577")
def test_undo_twice_reports_duplicate(wrapped, session, club):
    wrapped.post(undo_url(club, session), {"once_token": "undo4"})
    resp = wrapped.post(undo_url(club, session), {"once_token": "undo4"}, follow=True)
    assert DUPLICATE_MESSAGE in _msgs(resp)


@pytest.mark.story("U577")
def test_save_again_after_undo(wrapped, cast, session, club, url):
    wrapped.post(undo_url(club, session), {"once_token": "undo5"})
    wrapped.post(url, post_data(cast, once_token="tok2", **{f"c{cast[0].pk}-xp": "7"}))
    assert SessionWrapup.objects.filter(session=session).count() == 2
    assert SessionWrapup.objects.filter(session=session, undone_at__isnull=True).count() == 1


@pytest.mark.story("U577")
def test_undo_access(wrapped, login, player, game_master, session, club, other_club):
    u = undo_url(club, session)
    assert login(player).post(u, {"once_token": "x"}).status_code == 403
    assert login(game_master).get(u).status_code == 405
    other = PlaySession.objects.create(
        club=other_club,
        title="X",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
    )
    resp = login(game_master).post(
        reverse("play_sessions:wrapup_undo", args=[club.slug, other.pk]), {"once_token": "y"}
    )
    assert resp.status_code == 404


@pytest.fixture
def location(club):
    tile_map = Map.objects.create(club=club, name="Test Map")
    tile = Tile.objects.create(map=tile_map, q=1, r=1)
    return Location.objects.create(tile=tile, name="Old Mill")


@pytest.mark.story("U648")
def test_who_played_lists_marked_characters(login, game_master, url, cast):
    SessionAttendance.objects.filter(character=cast[1]).update(played=False)
    html = login(game_master).get(url).content.decode()
    assert "Who played (<span data-who-count>1</span>)" in html
    assert f'data-who-chip="{cast[1].pk}" hidden' in html
    assert f'data-who-chip="{cast[0].pk}" hidden' not in html


@pytest.mark.story("U648")
def test_locations_are_checkboxes_and_credit(login, game_master, url, cast, location):
    html = login(game_master).get(url).content.decode()
    assert 'type="checkbox" name="locations"' in html
    resp = login(game_master).post(
        url, post_data(cast, locations=str(location.pk), credit_kind="explored")
    )
    assert resp.status_code == 302
    assert LocationCredit.objects.filter(location=location, kind="explored").exists()


@pytest.mark.story("U648")
def test_nobody_marked_disables_form(login, game_master, url, club, session, player):
    m = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=m, name="Aria")
    html = login(game_master).get(url).content.decode()
    assert "<fieldset disabled" in html
    assert "No one is marked as played yet." in html
    assert reverse("play_sessions:attendance", args=[club.slug, session.pk]) in html


@pytest.mark.story("U648")
def test_rsvp_yes_without_attendance_is_not_marked(login, game_master, url, cast, session):
    SessionAttendance.objects.all().delete()
    html = login(game_master).get(url).content.decode()
    assert "<fieldset disabled" in html
    resp = login(game_master).post(url, post_data(cast))
    assert resp.status_code == 200
    assert "No one is marked as played yet. Take attendance first." in resp.content.decode()
    assert not SessionWrapup.objects.exists()


@pytest.mark.story("U2431")
def test_give_sentence_counts_tiles():
    assert give_sentence([], [], 0, 0, 2) == "This will give visits on 2 tiles."
    assert give_sentence([100], [], 0, 0, 1) == (
        "This will give 100 XP each to 1 character and visits on 1 tile."
    )


@pytest.mark.story("U648")
def test_give_sentence_parts():
    assert give_sentence([], [], 0, 0) == "This will give no XP, points, loot or map credit."
    assert (
        give_sentence([300, 300], [2, 2], 1, 1) == "This will give 300 XP each to 2 characters, "
        "2 downtime points each, coins or items to 1 character, and map credit for 1 location."
    )
    assert give_sentence([100, 200], [], 0, 0) == (
        "This will give 300 XP in total to 2 characters."
    )
    assert give_sentence([], [1], 0, 2) == (
        "This will give 1 downtime point each to 1 character and map credit for 2 locations."
    )


@pytest.mark.story("U648")
def test_give_text_on_page(login, game_master, url, cast, location):
    a, b = cast
    data = post_data(
        cast,
        xp_all="300",
        points_all="2",
        locations=str(location.pk),
        **{f"c{a.pk}-coins_gp": "5", f"c{b.pk}-xp": "abc"},
    )
    data["once_token"] = ""
    resp = login(game_master).post(url, data)
    assert resp.status_code == 200
    assert resp.context["give_text"] == (
        "This will give 300 XP each to 2 characters, 2 downtime points each, "
        "coins or items to 1 character, and map credit for 1 location."
    )


@pytest.mark.story("U995")
def test_summary_shows_coins_in_gp(login, game_master, url, cast):
    client = login(game_master)
    a = cast[0]
    client.post(url, post_data(cast, **{f"c{a.pk}-coins_gp": "20"}))
    resp = client.get(url)
    html = resp.content.decode()
    assert "Wrapped up" in html
    assert "2000 cp" not in html
    assert ">gp<" in html or "gp</abbr>" in html
