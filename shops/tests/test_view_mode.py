"""Unit tests for the shop view-mode helper and the two shop views (U256)."""

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse

from shops.view_mode import (
    COOKIE_NAME,
    DEFAULT_VIEW,
    MAX_AGE,
    SHELVES,
    TABLE,
    VIEWS,
    current_view,
    remember_view,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U256")]


def url(name, club, *args):
    return reverse(f"shops:{name}", args=[club.slug, *args])


# --- current_view -----------------------------------------------------------


def test_default_is_table():
    request = RequestFactory().get("/")
    assert current_view(request) == DEFAULT_VIEW


@pytest.mark.parametrize("value", VIEWS)
def test_valid_query_value(value):
    request = RequestFactory().get(f"/?view={value}")
    assert current_view(request) == value


def test_valid_cookie_is_used():
    request = RequestFactory().get("/")
    request.COOKIES[COOKIE_NAME] = SHELVES
    assert current_view(request) == SHELVES


def test_query_beats_cookie():
    request = RequestFactory().get(f"/?view={TABLE}")
    request.COOKIES[COOKIE_NAME] = SHELVES
    assert current_view(request) == TABLE


def test_bad_query_gives_default_not_cookie():
    request = RequestFactory().get("/?view=garbage")
    request.COOKIES[COOKIE_NAME] = SHELVES
    assert current_view(request) == DEFAULT_VIEW


def test_bad_cookie_gives_default():
    request = RequestFactory().get("/")
    request.COOKIES[COOKIE_NAME] = "garbage"
    assert current_view(request) == DEFAULT_VIEW


# --- remember_view ----------------------------------------------------------


def test_remember_view_sets_cookie():
    request = RequestFactory().get(f"/?view={SHELVES}")
    response = remember_view(request, HttpResponse())
    cookie = response.cookies[COOKIE_NAME]
    assert cookie.value == SHELVES
    assert cookie["max-age"] == MAX_AGE
    assert cookie["samesite"] == "Lax"
    assert cookie.get("httponly") == ""
    assert cookie["path"] == "/"


def test_remember_view_sets_nothing_for_bad_query():
    request = RequestFactory().get("/?view=garbage")
    response = remember_view(request, HttpResponse())
    assert COOKIE_NAME not in response.cookies


def test_remember_view_sets_nothing_without_query():
    request = RequestFactory().get("/")
    response = remember_view(request, HttpResponse())
    assert COOKIE_NAME not in response.cookies


# --- views ------------------------------------------------------------------


def test_detail_view_mode(login, player, club, shop, always_open, stock):
    c = login(player)
    response = c.get(url("detail", club, shop.id))
    assert response.context["view_mode"] == TABLE
    assert response.context["rows"]
    assert response.context["shop_url"]

    response = c.get(url("detail", club, shop.id) + "?view=shelves")
    assert response.context["view_mode"] == SHELVES
    assert response.cookies[COOKIE_NAME].value == SHELVES


def test_stock_fragment_default_and_query(login, player, club, shop, always_open, stock):
    c = login(player)
    response = c.get(url("stock_fragment", club, shop.id))
    assert response.context["view_mode"] == TABLE
    assert response.context["rows"]
    assert response.context["shop_url"]

    response = c.get(url("stock_fragment", club, shop.id) + "?view=shelves")
    assert response.context["view_mode"] == SHELVES


def test_stock_fragment_honours_cookie(login, player, club, shop, always_open, stock):
    c = login(player)
    c.cookies[COOKIE_NAME] = SHELVES
    response = c.get(url("stock_fragment", club, shop.id))
    assert response.context["view_mode"] == SHELVES
