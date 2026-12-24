import pytest
from django.urls import reverse

from accounts import plan_limits as pl
from accounts.models import Club, Membership, User
from config import plans
from player_characters.models import Character

pytestmark = pytest.mark.django_db


def url(club):
    return reverse("accounts:club_plan_use", args=[club.slug])


def owned(club, plan=plans.FREE):
    owner = User.objects.create_user("owner@example.com", password="pw", plan=plan)
    club.owner = owner
    club.save()
    return owner


def body(client, club):
    r = client.get(url(club))
    assert r.status_code == 200
    return r.content.decode()


@pytest.mark.story("U1385")
def test_rows_match_usage(club, club_admin, player, login):
    owner = owned(club)
    text = body(login(club_admin), club)
    used = pl.usage(club)
    assert f"{used['players']} of 10" in text
    assert f"{pl.owned_club_count(owner)} of 1" in text
    assert "Clubs the owner has" in text


@pytest.mark.story("U1385")
def test_unlimited_and_ownerless(club, club_admin, login):
    text = body(login(club_admin), club)
    assert "No limit" in text
    assert "<progress" not in text
    assert "Clubs the owner has" not in text


@pytest.mark.story("U1385")
def test_at_and_over_limit(club, club_admin, player, login, monkeypatch):
    owned(club)
    limits = {**plans.LIMITS, plans.FREE: {**plans.LIMITS[plans.FREE], "players": 2}}
    monkeypatch.setattr(plans, "LIMITS", limits)
    text = body(login(club_admin), club)
    assert "At the limit" in text
    limits[plans.FREE]["players"] = 1
    text = body(login(club_admin), club)
    assert "Over the limit" in text
    assert 'max="1" value="1"' in text


@pytest.mark.story("U1385")
def test_characters_note_and_deactivated_member(club, club_admin, player, login):
    owned(club)
    m = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=m, name="Aria")
    player.is_active = False
    player.save()
    text = body(login(club_admin), club)
    assert "Characters of people who left count until you archive them." in text
    assert pl.usage(club)["characters"] == 1
    assert "1 of 15" in text


@pytest.mark.story("U1386")
def test_access(club, club_admin, game_master, player, login):
    owner = owned(club)
    Membership.objects.create(user=owner, club=club)
    assert login(club_admin).get(url(club)).status_code == 200
    assert login(owner).get(url(club)).status_code == 200
    assert login(game_master).get(url(club)).status_code == 403
    assert login(player).get(url(club)).status_code == 403
    assert login(club_admin).post(url(club)).status_code == 405


@pytest.mark.story("U1387")
def test_features_and_links(club, club_admin, login):
    owner = owned(club)
    client = login(club_admin)
    assert "Needs Plus" in body(client, club)
    owner.plan = plans.PLUS
    owner.save()
    club = Club.objects.get(pk=club.pk)
    text = body(client, club)
    assert "Quests: On" in text
    assert "Needs Plus" not in text
    assert reverse("plans") in text
    settings = client.get(reverse("accounts:club_settings", args=[club.slug])).content.decode()
    assert url(club) in settings
