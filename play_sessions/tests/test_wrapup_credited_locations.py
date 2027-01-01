"""The saved wrap-up names the locations it credited (U2457)."""

from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Membership
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.tests.test_wrapup_location_offers import place
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2457")]
User = get_user_model()


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def cast(club, session, player):
    m = Membership.objects.get(user=player, club=club)
    PlayerRSVP.objects.create(session=session, member=m, answer="yes")
    out = []
    for name in ("Aria", "Bo"):
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)
        out.append(char)
    return out


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


@pytest.fixture
def tower(club):
    return place(club)


def post_data(cast, extra):
    data = {"once_token": "t", "recap": "Done."}
    for c in cast:
        data[f"c{c.pk}-played"] = "on"
        data.update({f"items_{c.pk}-TOTAL_FORMS": "0", f"items_{c.pk}-INITIAL_FORMS": "0"})
        data.update({f"items_{c.pk}-MIN_NUM_FORMS": "0", f"items_{c.pk}-MAX_NUM_FORMS": "1000"})
    return {**data, **extra}


def save(login, game_master, url, cast, tower, kind="explored"):
    data = post_data(cast, {"locations": [tower.pk], "credit_kind": kind})
    assert login(game_master).post(url, data).status_code == 302


def test_field_and_both_pages(login, game_master, url, cast, tower, club, session):
    save(login, game_master, url, cast, tower)
    assert SessionWrapup.objects.get().credited_locations == [
        {"location_id": tower.pk, "kind": "explored"}
    ]
    body = login(game_master).get(url).content.decode()
    assert "Locations credited: The Old Watchtower (Explored)." in body
    assert "No loot, XP or points were given." not in body
    tables = reverse("play_sessions:wrapup_tables", args=[club.slug, session.pk])
    assert "Locations credited: The Old Watchtower (Explored)." in (
        login(game_master).get(tables).content.decode()
    )


def test_deleted_location_is_left_out(login, game_master, url, cast, tower):
    save(login, game_master, url, cast, tower, kind="discovered")
    tower.delete()
    body = login(game_master).get(url).content.decode()
    assert "data-summary-locations" not in body


def test_no_locations_shows_no_line(login, game_master, url, cast, club, session):
    assert login(game_master).post(url, post_data(cast, {})).status_code == 302
    assert SessionWrapup.objects.get().credited_locations == []
    body = login(game_master).get(url).content.decode()
    assert "data-summary-locations" not in body
    assert "No loot, XP or points were given." in body
    tables = reverse("play_sessions:wrapup_tables", args=[club.slug, session.pk])
    assert "data-summary-locations" not in login(game_master).get(tables).content.decode()


def test_review_page_shows_proposed_locations(login, club, session, cast, tower, club_admin):
    guest = User.objects.create_user("g@example.com", password="pw", display_name="Guest")
    Membership.objects.create(user=guest, club=club)
    table = SessionTable.objects.create(session=session, name="G", gm=guest, gm_is_guest=True)
    update = TableUpdate.objects.create(
        table=table,
        source=TableUpdate.Source.GUEST,
        proposed_by=guest,
        payload={
            "played": [c.pk for c in cast],
            "locations": [tower.pk],
            "credit_kind": "discovered",
        },
    )
    review = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    body = login(club_admin).get(review).content.decode()
    assert "data-review-locations" in body
    assert "The Old Watchtower (Discovered)" in body
