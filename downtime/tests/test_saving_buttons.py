import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership
from downtime import saving
from downtime.models import DowntimeAction, DowntimeEntry, SavingGoal
from player_characters.models import Character, SelectedCharacter

pytestmark = pytest.mark.django_db


@pytest.fixture
def club():
    return Club.objects.create(name="Save Club", slug="save-club")


@pytest.fixture
def member(club, client):
    user = get_user_model().objects.create_user("saver@example.com", password="pw")
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(name="Saver", club=club, owner=membership)
    SelectedCharacter.objects.create(membership=membership, character=character)
    client.login(username="saver@example.com", password="pw")
    return character


def _action(club, name="Dig", **kw):
    action = DowntimeAction.objects.create(club=club, name=name, cost=3, **kw)
    DowntimeEntry.objects.create(action=action, label="Find", weight=1)
    return action


def _set(client, club, action, **data):
    return client.post(reverse("downtime:saving_set", args=[club.slug, action.pk]), data)


def _stop(client, club, **data):
    return client.post(reverse("downtime:saving_stop", args=[club.slug]), data)


@pytest.mark.story("U1255")
def test_set_stores_goal_and_card_shows_stop(client, club, member):
    action = _action(club)
    play = reverse("downtime:play", args=[club.slug])
    page = client.get(play).content.decode()
    assert "Save for this" in page
    resp = _set(client, club, action, next=play + "?cost=3%2B")
    assert resp.status_code == 302
    assert resp["Location"] == play + "?cost=3%2B"
    assert SavingGoal.objects.get(character=member).action == action
    page = client.get(play).content.decode()
    assert "Saving for this." in page
    assert "Stop saving" in page


@pytest.mark.story("U1255")
def test_second_goal_replaces_first(client, club, member):
    first, second = _action(club, "One"), _action(club, "Two")
    _set(client, club, first)
    _set(client, club, second)
    assert SavingGoal.objects.filter(character=member).count() == 1
    assert saving.current_goal(member).action == second
    page = client.get(reverse("downtime:play", args=[club.slug])).content.decode()
    assert page.count("Stop saving") == 1


@pytest.mark.story("U1256")
def test_stop_removes_goal(client, club, member):
    action = _action(club)
    _set(client, club, action)
    assert _stop(client, club).status_code == 302
    assert not SavingGoal.objects.filter(character=member).exists()


@pytest.mark.story("U1255")
def test_get_is_405_and_foreign_next_ignored(client, club, member):
    action = _action(club)
    assert (
        client.get(reverse("downtime:saving_set", args=[club.slug, action.pk])).status_code == 405
    )
    assert client.get(reverse("downtime:saving_stop", args=[club.slug])).status_code == 405
    resp = _set(client, club, action, next="https://evil.example/")
    assert resp["Location"] == reverse("downtime:play", args=[club.slug])


@pytest.mark.story("U1255")
def test_cannot_save_for_other_club_or_held_action(client, club, member):
    other = Club.objects.create(name="Other", slug="other")
    foreign = _action(other)
    assert _set(client, club, foreign).status_code == 404
    held = _action(club, "Held", start_date=None)
    DowntimeAction.objects.filter(pk=held.pk).update(end_date="2000-01-01")
    _set(client, club, held)
    assert not SavingGoal.objects.exists()


@pytest.mark.story("U1255")
def test_dead_character_stores_no_goal(client, club, member):
    action = _action(club)
    Character.objects.filter(pk=member.pk).update(archived_at=timezone.now())
    _set(client, club, action)
    assert not SavingGoal.objects.exists()


@pytest.mark.story("U1255")
def test_adventure_page_sets_and_stops(client, club, member):
    from downtime.models import AdventurePrompt

    action = DowntimeAction.objects.create(club=club, name="Quest", cost=1)
    AdventurePrompt.objects.create(action=action, text="Go", order=0, is_root=True)
    url = reverse("downtime:adventure_start", args=[club.slug, action.pk])
    page = client.get(url).content.decode()
    assert "Save for this" in page
    _set(client, club, action, next=url)
    assert SavingGoal.objects.filter(character=member, action=action).exists()
    assert "Stop saving" in client.get(url).content.decode()
    _stop(client, club, next=url)
    assert not SavingGoal.objects.exists()
