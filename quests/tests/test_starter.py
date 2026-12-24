"""Tests for the Torches for the Watch starter quest (U1055)."""

import pytest
from django.urls import reverse

from accounts.models import Club, User
from accounts.starter_content import seed_starter_content
from config import plans
from items.models import Item
from quests.models import Quest
from quests.starter import seed_torches_quest
from quests.tests.test_manage import _post

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1055")]

BADGE = ">Starter</span>"
TEXT = (
    "The night watch is running low on torches. Bring them a bundle from the General Store "
    "and the sergeant will see you paid."
)


def _owned(plan):
    owner = User.objects.create_user(f"{plan}@example.com", password="pw", display_name="O")
    owner.plan = plan
    owner.save()
    club = Club.objects.create(name="C", slug=f"c-{plan}", owner=owner)
    Item.objects.create(club=club, name="Torch", value_cp=1)
    return club


def test_plus_club_gets_quest():
    club = _owned(plans.PLUS)
    seed_starter_content(club)
    quest = Quest.objects.get(club=club)
    assert quest.name == "Torches for the Watch"
    assert quest.description == TEXT
    assert quest.start_date is None and quest.end_date is None
    assert quest.max_per_character == 1
    assert quest.is_starter
    req = quest.requirements.get()
    assert (req.item.name, req.quantity) == ("Torch", 5)
    rew = quest.rewards.get()
    assert rew.item is None and rew.coins == 500


def test_free_club_gets_no_quest():
    club = _owned(plans.FREE)
    seed_starter_content(club)
    assert not Quest.objects.filter(club=club).exists()


def test_missing_torch_creates_nothing():
    club = Club.objects.create(name="N", slug="n")
    assert seed_torches_quest(club) is None
    assert not Quest.objects.exists()
    assert not Item.objects.exists()


def test_admin_sees_badge_on_list(club, club_admin_client):
    Item.objects.create(club=club, name="Torch", value_cp=1)
    seed_torches_quest(club)
    resp = club_admin_client.get(reverse("quests:manage", args=[club.slug]))
    assert BADGE in resp.content.decode()


def test_player_sees_no_badge(club, login, player):
    Item.objects.create(club=club, name="Torch", value_cp=1)
    quest = seed_torches_quest(club)
    client = login(player)
    for url in (
        reverse("quests:index", args=[club.slug]),
        reverse("quests:detail", args=[club.slug, quest.pk]),
    ):
        assert BADGE not in client.get(url).content.decode()


def test_edit_clears_starter(club, club_admin_client):
    torch = Item.objects.create(club=club, name="Torch", value_cp=1)
    quest = seed_torches_quest(club)
    data = _post(reqs=[(torch, 5)], rews=[{"gp": 5}], name="Renamed")
    resp = club_admin_client.post(reverse("quests:edit", args=[club.slug, quest.pk]), data)
    assert resp.status_code == 302
    quest.refresh_from_db()
    assert quest.name == "Renamed"
    assert not quest.is_starter
