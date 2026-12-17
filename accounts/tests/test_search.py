"""Ctrl+K search: club-scoped JSON results for characters, items, shops, quests and people.

Every test hits the real ``accounts:search`` view, so the middleware,
the ``club_member_required`` decorator and the visibility rules all run.
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from items.models import Item
from player_characters.models import Character
from quests.models import Quest
from shops.models import Shop

pytestmark = pytest.mark.django_db


def surl(club):
    return reverse("accounts:search", args=[club.slug])


def join(club, email, name, **flags):
    user = User.objects.create_user(email, password="pw", display_name=name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


def results(login, club, user, q=""):
    resp = login(user).get(surl(club), {"q": q})
    assert resp.status_code == 200, resp.content.decode()
    return resp.json()["results"]


@pytest.mark.story("U570")
def test_finds_each_kind_caps_at_five_and_returns_four_keys(login, club, club_admin):
    owner_user = join(club, "owner@example.com", "Owner", is_club_admin=True)
    owner = Membership.objects.get(user=owner_user, club=club)
    for i in range(6):
        Character.objects.create(club=club, owner=owner, name=f"Hero {i}")
    Item.objects.create(club=club, name="Rope", rarity="common")
    Shop.objects.create(club=club, name="The Stall")
    Quest.objects.create(club=club, name="Goblin Caves")
    join(club, "friend@example.com", "Friend")

    data = results(login, club, club_admin, "hero")
    assert len(data) == 5  # six matches, capped at five per kind
    assert [r["kind"] for r in data] == ["character"] * 5
    assert set(data[0]) == {"kind", "label", "detail", "url", "actions"}

    data = results(login, club, club_admin, "rope")
    assert data == [
        {
            "kind": "item",
            "label": "Rope",
            "detail": "Common",
            "url": reverse("items:detail", args=[club.slug, Item.objects.get(name="Rope").pk]),
        }
    ]

    data = results(login, club, club_admin, "stall")
    assert [r["kind"] for r in data] == ["shop"]
    assert data[0]["label"] == "The Stall"

    data = results(login, club, club_admin, "goblin")
    assert [r["kind"] for r in data] == ["quest"]
    assert data[0]["label"] == "Goblin Caves"

    data = results(login, club, club_admin, "friend")
    assert [r["kind"] for r in data] == ["person"]
    assert data[0]["label"] == "Friend"

    assert results(login, club, club_admin, "h") == []  # fewer than 2 characters


@pytest.mark.story("U570")
def test_character_links_detail_for_owner_and_gm_directory_for_others(
    login, club, club_admin, player, game_master
):
    owner = Membership.objects.get(user=player, club=club)
    aria = Character.objects.create(club=club, owner=owner, name="Aria Windrunner")
    Character.objects.create(club=club, owner=owner, name="Zed", archived_at=timezone.now())

    data = results(login, club, player, "aria")
    assert data[0]["url"] == reverse("characters:detail", args=[club.slug, aria.pk])
    assert data[0]["detail"] == "Player"

    data = results(login, club, game_master, "aria")
    assert data[0]["url"] == reverse("characters:detail", args=[club.slug, aria.pk])

    data = results(login, club, club_admin, "aria")
    assert data[0]["url"] == reverse("characters:detail", args=[club.slug, aria.pk])

    other = join(club, "other@example.com", "Other")
    data = results(login, club, other, "aria")
    assert data[0]["url"] == reverse("characters:directory", args=[club.slug])
    assert data[0]["detail"] == "Player"

    assert results(login, club, club_admin, "zed") == []  # archived


@pytest.mark.story("U570")
def test_deactivated_owners_characters_hidden_from_players(login, club, club_admin, player):
    gone_user = join(club, "gone@example.com", "Gone")
    gone = Membership.objects.get(user=gone_user, club=club)
    gone.deactivated_at = timezone.now()
    gone.save()
    Character.objects.create(club=club, owner=gone, name="Mute")

    assert results(login, club, player, "mute") == []
    data = results(login, club, club_admin, "mute")
    assert [r["label"] for r in data] == ["Mute"]


@pytest.mark.story("U570")
def test_player_gets_no_closed_shop(login, club, club_admin, player):
    Shop.objects.create(club=club, name="The Closed Shop")  # no rotation -> closed

    assert results(login, club, player, "closed") == []

    data = results(login, club, club_admin, "closed")
    assert [r["label"] for r in data] == ["The Closed Shop"]
    assert data[0]["detail"] == "Closed"
    assert data[0]["url"] == reverse("shops:detail", args=[club.slug, Shop.objects.get().pk])


@pytest.mark.story("U570")
def test_player_gets_no_quest_that_is_not_live(login, club, club_admin, player):
    today = timezone.localdate()
    Quest.objects.create(club=club, name="Live Quest")
    ended = Quest.objects.create(club=club, name="Ended Quest", end_date=today - timedelta(days=1))
    Quest.objects.create(club=club, name="Upcoming Quest", start_date=today + timedelta(days=1))

    data = results(login, club, player, "quest")
    assert [r["label"] for r in data] == ["Live Quest"]

    data = results(login, club, club_admin, "ended")
    assert data[0]["label"] == "Ended Quest"
    assert data[0]["detail"] == "Not live"
    assert data[0]["url"] == reverse("quests:edit", args=[club.slug, ended.pk])


@pytest.mark.story("U570")
def test_no_retired_item(login, club, player):
    Item.objects.create(club=club, name="Rope", retired=False)
    Item.objects.create(club=club, name="Old Scroll", retired=True)

    assert results(login, club, player, "scroll") == []
    data = results(login, club, player, "rope")
    assert [r["label"] for r in data] == ["Rope"]


@pytest.mark.story("U570")
def test_no_match_on_gm_details_only(login, club, player):
    Item.objects.create(
        club=club, name="Cursed Ring", gm_details="Cursed by the lich", retired=False
    )

    assert results(login, club, player, "lich") == []


@pytest.mark.story("U570")
def test_player_gets_no_email(login, club, club_admin, player, game_master):
    join(club, "friend@example.com", "Friend")

    data = results(login, club, player, "friend")
    assert data == [
        {
            "kind": "person",
            "label": "Friend",
            "detail": "Player",
            "url": reverse("accounts:index", args=[club.slug]),
        }
    ]
    assert "@" not in str(data)

    # Searching by the email part gives no person for a player.
    assert results(login, club, player, "example") == []

    # A plain game master is not an admin: no email, no email match either.
    data = results(login, club, game_master, "friend")
    assert data[0]["detail"] == "Player"
    assert "@" not in str(data)
    assert results(login, club, game_master, "example") == []


@pytest.mark.story("U570")
def test_club_admin_sees_email_and_matches_by_email(login, club, club_admin):
    join(club, "friend@example.com", "Friend", is_club_admin=True)

    data = results(login, club, club_admin, "friend")
    assert data[0]["kind"] == "person"
    assert "friend@example.com" in data[0]["detail"]
    assert "Club admin" in data[0]["detail"]

    data = results(login, club, club_admin, "riend")
    assert [r["label"] for r in data] == ["Friend"]
    assert data[0]["url"] == reverse("accounts:index", args=[club.slug])


@pytest.mark.story("U570")
def test_other_club_records_never_appear(login, club, other_club, club_admin):
    owner = Membership.objects.get(user=join(club, "owner@example.com", "Owner"), club=club)
    other_owner = Membership.objects.get(
        user=join(other_club, "other@example.com", "Other"), club=other_club
    )
    Character.objects.create(club=club, owner=owner, name="Aria")
    Character.objects.create(club=other_club, owner=other_owner, name="Aria")
    Item.objects.create(club=club, name="Rope")
    Item.objects.create(club=other_club, name="Rope")
    Shop.objects.create(club=club, name="The Stall")
    Shop.objects.create(club=other_club, name="The Stall")
    Quest.objects.create(club=club, name="Goblin Caves")
    Quest.objects.create(club=other_club, name="Goblin Caves")
    join(club, "friend@example.com", "Friend")
    join(other_club, "friend-other@example.com", "Friend")

    for q, kind in (
        ("aria", "character"),
        ("rope", "item"),
        ("stall", "shop"),
        ("goblin", "quest"),
        ("friend", "person"),
    ):
        data = results(login, club, club_admin, q)
        assert len(data) == 1
        assert data[0]["kind"] == kind


@pytest.mark.story("U570")
def test_non_member_gets_404(login, club, other_club):
    join(other_club, "visitor@example.com", "Visitor")
    resp = login(User.objects.get(email="visitor@example.com")).get(surl(club), {"q": "a"})
    assert resp.status_code == 404


@pytest.mark.story("U570")
def test_anonymous_gets_a_redirect(client, club):
    resp = client.get(surl(club), {"q": "a"})
    assert resp.status_code == 302


@pytest.mark.story("U570")
def test_shops_feature_off_hides_shops(login, club, club_admin, club_features_off):
    club_features_off(club, "shops")
    Shop.objects.create(club=club, name="The Stall")

    assert results(login, club, club_admin, "stall") == []
