import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership, User
from quests.tests.conftest import (  # noqa: F401
    ended_quest,
    give,
    limited_quest,
    other_club_quest,
    quest,
    reward_item,
    upcoming_quest,
)


def _member(club, email, name, **flags):
    user = User.objects.create_user(email, password="pw", display_name=name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


@pytest.fixture
def club_b_member(other_club):
    return _member(other_club, "bmember@example.com", "B Member")


@pytest.fixture
def club_b_admin(other_club):
    return _member(other_club, "badmin@example.com", "B Admin", is_club_admin=True)


# --- Shared HTMX / modal fixtures -------------------------------------------


@pytest.fixture
def modal_response():
    """GET a URL with HX-Request header, assert 200, and return the response.

    Usage:
        def test_my_modal(client, modal_response):
            response = modal_response(client, '/my/url/')
            assert 'my-modal' in response.content.decode()
    """

    def _get(client: Client, url: str):
        response = client.get(url, HTTP_HX_REQUEST="true")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        return response

    return _get


@pytest.fixture
def modal_form_submit():
    """POST form data with HX-Request header and return the response.

    Usage:
        def test_my_form(client, modal_form_submit):
            response = modal_form_submit(client, '/my/url/', {'field': 'value'})
            assert response.status_code == 204
    """

    def _post(client: Client, url: str, data: dict):
        return client.post(url, data, HTTP_HX_REQUEST="true")

    return _post


@pytest.fixture
def assert_hx_trigger():
    """Assert that an HX-Trigger header contains a given trigger name.

    Usage:
        def test_my_trigger(assert_hx_trigger, response):
            assert_hx_trigger(response, 'appModalClose')
    """

    def _check(response, trigger_name: str):
        hx_trigger = response.headers.get("HX-Trigger", "")
        assert trigger_name in hx_trigger, (
            f"HX-Trigger '{trigger_name}' not found in '{hx_trigger}'"
        )

    return _check


@pytest.fixture
def dashboard_url():
    """Reverse the player_dashboard URL for a given club slug.

    Usage:
        def test_dashboard(dashboard_url):
            url = dashboard_url('my-club')
    """

    def _reverse(club_slug: str):
        return reverse("accounts:player_dashboard", args=[club_slug])

    return _reverse


@pytest.fixture
def sell_junk_url():
    """Reverse the shops:sell_junk URL for a given club slug and shop pk.

    Usage:
        def test_sell_junk(sell_junk_url):
            url = sell_junk_url('my-club', shop.pk)
    """

    def _reverse(club_slug: str, shop_pk: int):
        return reverse("shops:sell_junk", args=[club_slug, shop_pk])

    return _reverse
