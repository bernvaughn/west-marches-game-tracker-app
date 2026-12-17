"""Tests for the downtime spend modal views."""

import pytest

from accounts.models import Membership
from downtime import services as downtime_services
from downtime.models import DowntimeAction, DowntimeEntry


class MockRequest:
    def __init__(self, club, user):
        self.club = club
        self.user = user


def _membership(player, club):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def action(club):
    from datetime import timedelta

    from django.utils import timezone

    return DowntimeAction.objects.create(
        club=club,
        name="Work at a bakery",
        cost=1,
        start_date=timezone.localdate() - timedelta(days=1),
    )


@pytest.fixture
def entries(action):
    return [
        DowntimeEntry.objects.create(action=action, label="Bread", weight=3, coins=10, order=0),
        DowntimeEntry.objects.create(action=action, label="Nothing", weight=1, order=1),
    ]


@pytest.mark.django_db
def test_downtime_spend_partial_non_htmx_get_redirects(
    club, player, character, action, entries, login
):
    """Non-HTMX GET on spend partial redirects to downtime play page."""
    downtime_services.award(character, 1, note="test", by=player)
    c = login(player)
    resp = c.get(f"/c/{club.slug}/accounts/dashboard/partial/downtime_spend/{action.pk}/")
    assert resp.status_code == 302
    assert resp.url == f"/c/{club.slug}/downtime/"


@pytest.mark.django_db
def test_downtime_spend_partial_htmx_get_returns_confirm_modal(
    club, player, character, action, entries, login
):
    """HTMX GET returns a confirm modal with a form that posts to the spend URL."""
    downtime_services.award(character, 1, note="test", by=player)
    c = login(player)
    spend_url = f"/c/{club.slug}/accounts/dashboard/partial/downtime_spend/{action.pk}/"
    resp = c.get(spend_url, HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    body = resp.content.decode()
    assert f'hx-post="{spend_url}"' in body
    assert 'hx-target="#app-modal .modal-content"' in body
    assert "csrfmiddlewaretoken" in body
    assert "Take the job" in body
    assert action.name in body
    assert "Bread" in body and "75.0%" in body
    assert "No reward" not in body
    assert "/result/0/" not in body
    # The GET spends nothing.
    assert downtime_services.balance(character) == 1


@pytest.mark.django_db
def test_downtime_spend_partial_htmx_post_spends_and_returns_result(
    club, player, character, action, entries, login
):
    """HTMX POST spends the point and returns the spin and result modal."""
    downtime_services.award(character, 2, note="test", by=player)
    c = login(player)
    spend_url = f"/c/{club.slug}/accounts/dashboard/partial/downtime_spend/{action.pk}/"
    resp = c.post(spend_url, HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    assert downtime_services.balance(character) == 1
    body = resp.content.decode()
    assert "downtime-wheel-data-modal" in body
    assert "downtimeSpent" in resp["HX-Trigger"]
