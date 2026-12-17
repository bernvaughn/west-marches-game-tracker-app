"""Dashboard leads with the next session and the to-do list (story U551).

The dashboard order is: page header, next session card with RSVP, ready
(to-do) card, recent awards, character header, then the other provider cards.
"""

import pytest
from django.urls import reverse

from accounts.features import set_feature
from accounts.tests.test_dashboard_ready import _upcoming_session
from ledger.services import Line, record


@pytest.fixture
def award(club, character, player, item):
    """A ledger award so the recent-awards card renders."""
    record(character, "award", [Line(item=item, quantity=1)], note="test award", actor=player)


@pytest.mark.django_db
@pytest.mark.story("U551")
def test_dashboard_leads_with_next_session_and_ready(club, player, character, award, login):
    _upcoming_session(club)

    c = login(player)
    response = c.get(reverse("accounts:player_dashboard", args=[club.slug]))
    assert response.status_code == 200
    content = response.content.decode()

    next_index = content.index('id="dashboard-card-next_session"')
    ready_index = content.index('id="dashboard-card-ready"')
    awards_index = content.index("Latest awards")
    header_index = content.index("wm-dashboard-header")
    quests_index = content.index('id="dashboard-card-quests"')

    assert next_index < ready_index < awards_index < header_index < quests_index

    # Each lead card renders once.
    assert content.count('id="dashboard-card-next_session"') == 1
    assert content.count('id="dashboard-card-ready"') == 1

    # The lead providers are out of the main grid, in LEAD_PROVIDER_KEYS order.
    lead_keys = [provider["key"] for provider in response.context["lead_providers"]]
    assert lead_keys == ["next_session", "ready"]
    grid_keys = [provider["key"] for provider in response.context["dashboard_providers"]]
    assert "next_session" not in grid_keys
    assert "ready" not in grid_keys

    # Subtitle.
    assert '<p class="wm-page-subtitle">What to do next</p>' in content
    assert '<p class="wm-page-subtitle">Quick actions</p>' not in content


@pytest.mark.django_db
@pytest.mark.story("U551")
def test_sessions_off_shows_ready_first(club, player, character, award, login):
    set_feature(club, "sessions", False)
    _upcoming_session(club)

    c = login(player)
    content = c.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()

    assert 'id="dashboard-card-next_session"' not in content
    ready_index = content.index('id="dashboard-card-ready"')
    awards_index = content.index("Latest awards")
    header_index = content.index("wm-dashboard-header")
    assert ready_index < awards_index < header_index


@pytest.mark.django_db
@pytest.mark.story("U551")
def test_dashboard_partial_still_refreshes_lead_cards(club, player, character, login):
    _upcoming_session(club)

    c = login(player)
    for key, card_id in (
        ("ready", "dashboard-card-ready"),
        ("next_session", "dashboard-card-next_session"),
    ):
        response = c.get(reverse("accounts:dashboard_partial", args=[club.slug, key]))
        assert response.status_code == 200, key
        assert card_id in response.content.decode()
