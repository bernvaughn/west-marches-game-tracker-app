"""Ctrl+K character actions: link-only rows for game masters and club admins."""

from urllib.parse import urlencode

import pytest
from django.urls import reverse

from accounts.models import Membership
from accounts.tests.test_search import results
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U571")]

SHEET = "Open Aria Windrunner's sheet"
LOOT = "Award loot to Aria Windrunner"
POINTS = "Give downtime points to Aria Windrunner"


@pytest.fixture
def aria(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Aria Windrunner")


def _only(data):
    assert [r["kind"] for r in data] == ["character"]
    return data[0]


def _urls(club, aria):
    return {
        SHEET: reverse("characters:detail", args=[club.slug, aria.pk]),
        LOOT: reverse("characters:adjust", args=[club.slug, aria.pk]),
        POINTS: reverse("downtime:points_award", args=[club.slug])
        + "?"
        + urlencode({"character": aria.pk}),
    }


@pytest.mark.parametrize("who", ["club_admin", "game_master"])
def test_gm_and_admin_get_three_actions(login, club, aria, who, request):
    user = request.getfixturevalue(who)
    row = _only(results(login, club, user, "aria"))
    urls = _urls(club, aria)
    assert row["actions"] == [{"label": k, "url": v} for k, v in urls.items()]
    assert row["actions"][2]["url"].endswith(f"?character={aria.pk}")


def test_player_gets_no_actions(login, club, aria, player):
    row = _only(results(login, club, player, "aria"))
    assert "actions" not in row


def test_feature_off_drops_action(login, club, club_admin, aria):
    club.disabled_features = ["downtime"]
    club.save()
    row = _only(results(login, club, club_admin, "aria"))
    assert [a["label"] for a in row["actions"]] == [SHEET, LOOT]


@pytest.mark.parametrize(
    ("q", "label"),
    [("award aria", LOOT), ("loot aria", LOOT), ("give aria", POINTS), ("open aria", SHEET)],
)
def test_action_word_narrows(login, club, club_admin, aria, q, label):
    row = _only(results(login, club, club_admin, q))
    assert [a["label"] for a in row["actions"]] == [label]


def test_player_action_word_finds_nothing(login, club, player, aria):
    assert results(login, club, player, "award aria") == []


def test_actions_stay_in_club(login, club, other_club, club_admin, aria):
    other_owner = Membership.objects.create(user=club_admin, club=other_club, is_club_admin=True)
    Character.objects.create(club=other_club, owner=other_owner, name="Aria Windrunner")
    row = _only(results(login, club, club_admin, "aria"))
    assert all(a["url"].startswith(f"/c/{club.slug}/") for a in row["actions"])
