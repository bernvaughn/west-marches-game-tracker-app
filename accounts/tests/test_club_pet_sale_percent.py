"""Tests for the club pet sale percentage setting (U282)."""

from types import SimpleNamespace

import pytest
from django.contrib.messages import get_messages
from django.test import Client
from django.urls import reverse

from accounts.features import set_feature
from pets.models import Pet
from pets.pricing import sale_quote

pytestmark = [pytest.mark.django_db, pytest.mark.story("U282")]

CLUB_SETTINGS = "accounts:club_settings"


def _client(user):
    c = Client()
    c.force_login(user)
    return c


def _messages(response):
    """Return the text of the flash messages stored on the request."""
    return [m.message for m in get_messages(response.wsgi_request)]


# --- Happy path ------------------------------------------------------------


@pytest.mark.story("U282")
def test_pet_sale_percent_label(club_admin, club):
    response = _client(club_admin).get(reverse(CLUB_SETTINGS, args=[club.slug]))
    html = response.content.decode()
    assert '<label class="form-label" for="id_pet_sale_percent">Pets sell for</label>' in html
    assert 'id="id_pet_sale_percent"' in html


def test_admin_post_25_saves_and_quotes(club_admin, club):
    """A club admin can set 25%; sale_quote of a 1000 cp pet pays 250 cp."""
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {"form": "pets", "pet_sale_percent": "25"})
    assert r.status_code == 302
    club.refresh_from_db()
    assert club.pet_sale_percent == 25
    quote = sale_quote(SimpleNamespace(value_cp=1000), club)
    assert quote.coins_cp == 250
    assert quote.can_sell is True
    assert any("pets sell for 25%" in m for m in _messages(r))


def test_post_zero_and_hundred_save(club_admin, club):
    """Zero and one hundred both save."""
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    for value in ("0", "100"):
        r = c.post(url, {"form": "pets", "pet_sale_percent": value})
        assert r.status_code == 302
    club.refresh_from_db()
    assert club.pet_sale_percent == 100


def test_post_zero_says_pays_nothing(club_admin, club):
    """Percent 0 means a sale pays nothing (reason + can_sell False)."""
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    c.post(url, {"form": "pets", "pet_sale_percent": "0"})
    club.refresh_from_db()
    assert club.pet_sale_percent == 0
    quote = sale_quote(SimpleNamespace(value_cp=1000), club)
    assert quote.coins_cp == 0
    assert quote.can_sell is False
    assert "0%" in quote.reason
    assert "pay nothing" in quote.reason


# --- Refused values --------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected_error",
    [
        ("-1", "Ensure this value is greater than or equal to 0."),
        ("101", "Ensure this value is less than or equal to 100."),
        ("12.5", "Enter a whole number."),
        ("abc", "Enter a whole number."),
        ("", "This field is required."),
    ],
)
def test_refused_values(club_admin, club, value, expected_error):
    """Out-of-range or non-whole values re-render with an error and save nothing."""
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    original = club.pet_sale_percent
    r = c.post(url, {"form": "pets", "pet_sale_percent": value})
    assert r.status_code == 200
    body = r.content.decode()
    assert expected_error in body
    club.refresh_from_db()
    assert club.pet_sale_percent == original


# --- Permissions -----------------------------------------------------------


def test_gm_not_admin_cannot_change(game_master, club):
    """A GM who is not a club admin gets 403 on GET and POST; value stays."""
    c = _client(game_master)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    original = club.pet_sale_percent
    assert c.get(url).status_code == 403
    r = c.post(url, {"form": "pets", "pet_sale_percent": "25"})
    assert r.status_code == 403
    club.refresh_from_db()
    assert club.pet_sale_percent == original


def test_player_post_403(player, club):
    """A player gets 403 on POST to the pets setting."""
    c = _client(player)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {"form": "pets", "pet_sale_percent": "25"})
    assert r.status_code == 403


def test_anonymous_post_redirects(club):
    """An anonymous user is redirected to login on POST."""
    c = Client()
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {"form": "pets", "pet_sale_percent": "25"})
    assert r.status_code == 302
    assert "/accounts/login/" in r.url


def test_site_admin_can_save(site_admin, club):
    """A site admin (superuser, no membership) can save the percentage."""
    c = _client(site_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.post(url, {"form": "pets", "pet_sale_percent": "30"})
    assert r.status_code == 302
    club.refresh_from_db()
    assert club.pet_sale_percent == 30


def test_other_club_admin_cannot_change(club_b_admin, club):
    """Another club's admin cannot change this club's percentage."""
    c = _client(club_b_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    original = club.pet_sale_percent
    r = c.post(url, {"form": "pets", "pet_sale_percent": "25"})
    assert r.status_code == 404
    club.refresh_from_db()
    assert club.pet_sale_percent == original


# --- Feature toggle --------------------------------------------------------


def test_pets_feature_off_hides_section_and_refuses_post(club_admin, club):
    """With pets off, the GET has no "Pets sell for" and POST form=pets is 403."""
    set_feature(club, "pets", False)
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Pets sell for" not in body
    original = club.pet_sale_percent
    r = c.post(url, {"form": "pets", "pet_sale_percent": "25"})
    assert r.status_code == 403
    club.refresh_from_db()
    assert club.pet_sale_percent == original


def test_pets_feature_on_shows_card(club_admin, club):
    """With pets on (default), the GET shows the card with the current value."""
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    r = c.get(url)
    assert r.status_code == 200
    body = r.content.decode()
    assert "Pets sell for" in body
    assert 'value="50"' in body


# --- Sold pets keep their stored percentage --------------------------------


def test_sold_pet_keeps_stored_percentage(club_admin, club, character):
    """A sold pet keeps sale_percent and sale_coins_cp when the club changes."""
    Pet.objects.create(
        character=character,
        name="Nibbles",
        kind="cat",
        symbol="@",
        status="sold",
        sale_percent=50,
        sale_coins_cp=500,
        value_cp=1000,
    )
    c = _client(club_admin)
    url = reverse(CLUB_SETTINGS, args=[club.slug])
    c.post(url, {"form": "pets", "pet_sale_percent": "25"})
    club.refresh_from_db()
    assert club.pet_sale_percent == 25
    pet = Pet.objects.get(name="Nibbles")
    assert pet.sale_percent == 50
    assert pet.sale_coins_cp == 500
    # A new quote reads the new club rate.
    quote = sale_quote(pet, club)
    assert quote.coins_cp == 250


def test_pets_input_group_wraps_instead_of_squeezing(club_admin, club):
    """The pets input group carries the class that keeps the number box wide on a phone."""
    r = _client(club_admin).get(reverse(CLUB_SETTINGS, args=[club.slug]))
    assert r.status_code == 200
    assert 'class="input-group mb-3 wm-input-group-number"' in r.content.decode()
