import datetime

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from downtime.models import DowntimePointEntry
from player_characters.models import Character

from .test_activity import member

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1014")]


def get(client, club, user, **params):
    client.force_login(user)
    return client.get(reverse("accounts:index", args=[club.slug]), params)


def names(response):
    return [m.user.display_name for m in response.context["members"]]


def points(character, delta):
    DowntimePointEntry.objects.create(
        character=character, delta=delta, kind=DowntimePointEntry.Kind.AWARD
    )


def test_staff_see_both_columns_and_values(club, client):
    gm = member(club, "gm", is_game_master=True)
    ann = member(club, "ann")
    member(club, "bob")
    club.timezone = "Pacific/Auckland"
    club.save()
    seen = datetime.datetime(2026, 3, 1, 23, 30, tzinfo=datetime.UTC)  # 2 Mar in Auckland
    Membership.objects.filter(pk=ann.pk).update(last_seen=seen)
    one = Character.objects.create(club=club, owner=ann, name="one")
    two = Character.objects.create(club=club, owner=ann, name="two")
    gone = Character.objects.create(club=club, owner=ann, name="gone")
    dead = Character.objects.create(club=club, owner=ann, name="dead", died_on=timezone.localdate())
    points(one, 3)
    points(two, 4)
    points(gone, 50)
    points(dead, 60)
    Character.objects.filter(pk=gone.pk).update(archived_at=timezone.now())
    r = get(client, club, gm.user)
    html = r.content.decode()
    assert "Last visit" in html and "Unspent points" in html
    assert "2 Mar 2026" in html
    by = {m.user.display_name: m for m in r.context["members"]}
    assert by["ann"].unspent_points == 7
    assert by["bob"].unspent_points == 0


def test_never_sorts_oldest_both_ways(club, client):
    admin = member(club, "boss", is_club_admin=True)
    a = member(club, "ann")
    member(club, "bob")
    Membership.objects.filter(pk=a.pk).update(last_seen=timezone.now())
    asc = names(get(client, club, admin.user, sort="last_visit"))
    assert asc[0] == "bob"
    desc = names(get(client, club, admin.user, sort="last_visit", dir="desc"))
    assert desc[-1] == "bob"


def test_sort_by_points_both_ways(club, client):
    gm = member(club, "gm", is_game_master=True)
    a = member(club, "ann")
    b = member(club, "bob")
    points(Character.objects.create(club=club, owner=a, name="a"), 5)
    points(Character.objects.create(club=club, owner=b, name="b"), 9)
    asc = names(get(client, club, gm.user, sort="points"))
    assert asc == ["gm", "ann", "bob"]
    desc = names(get(client, club, gm.user, sort="points", dir="desc"))
    assert desc == ["bob", "ann", "gm"]


@pytest.mark.parametrize("key", ["last_visit", "points"])
def test_player_sees_neither_and_sort_falls_back(club, client, key):
    p = member(club, "zed")
    member(club, "amy")
    r = get(client, club, p.user, sort=key)
    html = r.content.decode()
    assert "Last visit" not in html and "Unspent points" not in html
    assert names(r) == ["amy", "zed"]


def test_query_count_is_flat(club, client):
    gm = member(club, "gm", is_game_master=True)

    def count():
        client.force_login(gm.user)
        with CaptureQueriesContext(connection) as ctx:
            client.get(reverse("accounts:index", args=[club.slug]))
        return len(ctx)

    for i in range(2):
        m = member(club, f"a{i}")
        points(Character.objects.create(club=club, owner=m, name=f"c{i}"), 2)
    count()  # warm the caches
    few = count()
    for i in range(2, 8):
        m = member(club, f"a{i}")
        points(Character.objects.create(club=club, owner=m, name=f"c{i}"), 2)
        points(Character.objects.create(club=club, owner=m, name=f"d{i}"), 1)
    assert count() == few


@pytest.mark.parametrize(("kind", "cols"), [("player", 5), ("gm", 7), ("admin", 9)])
def test_empty_row_colspan_matches_headers(club, client, kind, cols):
    kwargs = {"gm": {"is_game_master": True}, "admin": {"is_club_admin": True}}.get(kind, {})
    u = member(club, "me", **kwargs)
    r = get(client, club, u.user, q="nomatchatall")
    assert f'colspan="{cols}"' in r.content.decode()
