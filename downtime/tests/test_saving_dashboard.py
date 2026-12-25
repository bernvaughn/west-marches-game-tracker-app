"""U1257-U1259: the dashboard card for the action a character saves for."""

import pytest
from django.urls import reverse

from downtime import saving, services

pytestmark = pytest.mark.django_db


def _dashboard(login, player, club):
    response = login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert response.status_code == 200
    return response.content.decode()


def _card(html):
    start = html.index('id="dashboard-card-saving"')
    return html[start : html.index("</div>\n</div>", start)]


@pytest.mark.story("U1257")
def test_card_is_hidden_without_a_goal(club, player, character, login):
    html = _dashboard(login, player, club)
    assert 'id="dashboard-card-saving"' in html
    assert "Saving for" not in html
    assert " hidden data-refresh-url" in html


@pytest.mark.story("U1257")
def test_card_shows_progress_toward_the_goal(club, player, character, action, entries, login):
    action.cost = 5
    action.save()
    services.award(character, 3)
    saving.set_goal(character, action)
    card = _card(_dashboard(login, player, club))
    assert "Saving for" in card
    assert "3 of 5 points" in card
    assert 'max="5" value="3"' in card
    assert "Start" not in card.replace("Saving", "")


@pytest.mark.story("U1258")
def test_card_offers_start_when_balance_is_enough(club, player, character, action, entries, login):
    action.cost = 2
    action.save()
    services.award(character, 4)
    saving.set_goal(character, action)
    card = _card(_dashboard(login, player, club))
    assert "Ready: start" in card
    assert reverse("accounts:dashboard_downtime_spend", args=[club.slug, action.pk]) in card
    assert "data-app-modal" in card


@pytest.mark.story("U1258")
def test_card_keeps_saving_line_at_the_weekly_limit(
    club, player, character, action, entries, login
):
    action.cost = 1
    action.per_week_limit = 1
    action.save()
    services.award(character, 5)
    saving.set_goal(character, action)
    services.spend(character, action, player)
    saving.set_goal(character, action)
    card = _card(_dashboard(login, player, club))
    assert "Done this week" in card
    assert "Ready: start" not in card


@pytest.mark.story("U1259")
def test_card_hides_after_the_action_is_started(club, player, character, action, entries, login):
    action.cost = 1
    action.save()
    services.award(character, 3)
    saving.set_goal(character, action)
    services.spend(character, action, player)
    html = _dashboard(login, player, club)
    assert "Saving for" not in html
    assert "Ready: start" not in html


@pytest.mark.story("U1259")
def test_card_hides_for_a_dead_character(club, player, character, action, entries, login):
    from django.utils import timezone

    saving.set_goal(character, action)
    character.died_on = timezone.localdate()
    character.save()
    html = _dashboard(login, player, club)
    assert "Saving for" not in html
