"""Tests for dashboard quest turn-in HTMX endpoint."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from items.models import Item
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_get_renders_modal(
    login, player, quest, character, item, give, modal_response, club
):
    """GET request returns the turn-in modal fragment."""
    give(character, item, 2)  # enough for requirements
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_response(c, url)
    body = response.content.decode()
    assert 'id="turn-in"' in body
    assert character.name in body
    assert "OK" in body  # items are available
    assert "Turn in as" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_get_shows_missing_when_not_enough(
    login, player, quest, character, item, modal_response, club
):
    """GET request shows missing items when character doesn't have enough."""
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_response(c, url)
    body = response.content.decode()
    assert "Missing" in body
    assert "disabled" in body.split('id="turn-in"')[1]


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_post_success(
    login, player, quest, character, item, give, modal_form_submit, assert_hx_trigger, club
):
    """POST request with sufficient items completes the quest."""
    give(character, item, 2)
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_form_submit(c, url, {})
    assert response.status_code == 204
    assert_hx_trigger(response, "appModalClose")
    assert_hx_trigger(response, "toast")
    assert_hx_trigger(response, "questCompleted")
    # Quest completion was created
    assert QuestCompletion.objects.filter(quest=quest, character=character).count() == 1


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_post_insufficient_items(
    login, player, quest, character, item, modal_form_submit, club
):
    """POST request with insufficient items returns 400 with error modal."""
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_form_submit(c, url, {})
    assert response.status_code == 400
    body = response.content.decode()
    assert "Missing" in body
    assert "disabled" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_post_quest_not_live(
    login, player, quest, character, item, give, modal_form_submit, club
):
    """POST request when quest is not live returns 404."""
    give(character, item, 2)
    quest.end_date = timezone.localdate() - timezone.timedelta(days=1)
    quest.save()
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_form_submit(c, url, {})
    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_post_club_full(
    login, player, quest, character, item, give, other_player, club, modal_form_submit
):
    """POST request when quest is full returns error."""
    from accounts.models import Membership
    from player_characters.models import Character

    owner = Membership.objects.get(user=other_player, club=club)
    other = Character.objects.create(club=club, owner=owner, name="Other")
    give(character, item, 2)
    quest.max_completions = 1
    quest.save()
    QuestCompletion.objects.create(quest=quest, character=other, date=timezone.localdate())
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_form_submit(c, url, {})
    assert response.status_code == 400
    body = response.content.decode()
    assert "This quest is full" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_post_per_character_limit(
    login, player, quest, character, item, give, modal_form_submit, club
):
    """POST request when character hit per-character limit returns error."""
    give(character, item, 4)
    quest.max_per_character = 1
    quest.save()
    c = login(player)
    # First turn-in succeeds
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    c.post(url, HTTP_HX_REQUEST="true")
    # Second turn-in fails
    response = modal_form_submit(c, url, {})
    assert response.status_code == 400
    body = response.content.decode()
    assert "maximum number of times" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_no_character(login, other_player, club, quest):
    """Returns 404 when user has no character in club."""
    from accounts.models import Membership, User

    user = User.objects.create_user("nochar@example.com", password="x", display_name="N")
    Membership.objects.create(user=user, club=club)
    c = login(user)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = c.get(url, HTTP_HX_REQUEST="true")
    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_cross_club_404(login, player, other_club_quest, club):
    """Returns 404 for quest in another club."""
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, other_club_quest.pk])
    response = c.get(url, HTTP_HX_REQUEST="true")
    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_not_live_404(
    login, player, upcoming_quest, character, item, give, club
):
    """Returns 404 for quest not yet live."""
    give(character, item, 2)
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, upcoming_quest.pk])
    response = c.get(url, HTTP_HX_REQUEST="true")
    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_get_shows_rewards(
    login, player, quest, character, modal_response, club
):
    """GET of the real dashboard endpoint shows the Rewards list (coins and items)."""
    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_response(c, url)
    body = response.content.decode()
    assert "Rewards" in body
    assert "Healing potion" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_get_shows_stacked_unit_names(
    login, player, character, club, give, modal_response
):
    """Needed, Has and Missing cells show the unit name for a stacked item."""
    arrows = Item.objects.create(
        club=club, name="Arrows", is_stacked=True, unit_name="arrows", value_cp=5
    )
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club, name="Arrow practice", start_date=today - timedelta(days=7)
    )
    QuestRequirement.objects.create(quest=quest, item=arrows, quantity=5)
    QuestReward.objects.create(quest=quest, coins=50)
    give(character, arrows, 2)

    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_response(c, url)
    body = response.content.decode()
    assert "5 arrows" in body
    assert "2 arrows" in body
    assert "Missing" in body
    assert "3 arrows" in body


@pytest.mark.django_db
@pytest.mark.story("S4")
def test_dashboard_quest_turnin_post_insufficient_items_shows_rewards_and_units(
    login, player, character, club, give, modal_form_submit
):
    """400 re-render after a failed turn-in still shows rewards and unit names."""
    arrows = Item.objects.create(
        club=club, name="Arrows", is_stacked=True, unit_name="arrows", value_cp=5
    )
    today = timezone.localdate()
    quest = Quest.objects.create(
        club=club, name="Arrow practice", start_date=today - timedelta(days=7)
    )
    QuestRequirement.objects.create(quest=quest, item=arrows, quantity=5)
    QuestReward.objects.create(quest=quest, coins=50)
    give(character, arrows, 2)  # have 2, need 5 -> turn-in fails

    c = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    response = modal_form_submit(c, url, {})
    assert response.status_code == 400
    body = response.content.decode()
    assert "Rewards" in body
    assert "5 arrows" in body
    assert "2 arrows" in body
    assert "Missing" in body
    assert "3 arrows" in body
