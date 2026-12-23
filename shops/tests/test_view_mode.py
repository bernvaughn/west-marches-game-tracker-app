"""Unit tests for the shop view-mode helper and the two shop views (U256)."""

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse

from shops.view_mode import (
    COOKIE_NAME,
    MAX_AGE,
    SHELVES,
    TABLE,
    VIEWS,
    chosen_view,
    current_view,
    remember_view,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U256")]


def url(name, club, *args):
    return reverse(f"shops:{name}", args=[club.slug, *args])


# --- current_view -----------------------------------------------------------


def test_default_is_shelves():
    request = RequestFactory().get("/")
    assert current_view(request) == SHELVES


@pytest.mark.parametrize("value", VIEWS)
def test_valid_query_value(value):
    request = RequestFactory().get(f"/?view={value}")
    assert current_view(request) == value


def test_valid_cookie_is_used():
    request = RequestFactory().get("/")
    request.COOKIES[COOKIE_NAME] = TABLE
    assert current_view(request) == TABLE


def test_query_beats_cookie():
    request = RequestFactory().get(f"/?view={TABLE}")
    request.COOKIES[COOKIE_NAME] = SHELVES
    assert current_view(request) == TABLE


def test_bad_query_gives_default_not_cookie():
    request = RequestFactory().get("/?view=garbage")
    request.COOKIES[COOKIE_NAME] = TABLE
    assert current_view(request) == SHELVES


def test_bad_cookie_gives_default():
    request = RequestFactory().get("/")
    request.COOKIES[COOKIE_NAME] = "garbage"
    assert current_view(request) == SHELVES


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
    assert response.context["view_mode"] == SHELVES
    assert response.context["rows"]
    assert response.context["shop_url"]

    response = c.get(url("detail", club, shop.id) + "?view=table")
    assert response.context["view_mode"] == TABLE
    assert response.cookies[COOKIE_NAME].value == TABLE


def test_stock_fragment_default_and_query(login, player, club, shop, always_open, stock):
    c = login(player)
    response = c.get(url("stock_fragment", club, shop.id))
    assert response.context["view_mode"] == SHELVES
    assert response.context["rows"]
    assert response.context["shop_url"]

    response = c.get(url("stock_fragment", club, shop.id) + "?view=table")
    assert response.context["view_mode"] == TABLE


def test_stock_fragment_honours_cookie(login, player, club, shop, always_open, stock):
    c = login(player)
    c.cookies[COOKIE_NAME] = TABLE
    response = c.get(url("stock_fragment", club, shop.id))
    assert response.context["view_mode"] == TABLE


# --- in-place view switch (U964) --------------------------------------------


@pytest.mark.story("U964")
@pytest.mark.parametrize(
    ("query", "expected"), [("?view=table", TABLE), ("?view=x", None), ("", None)]
)
def test_chosen_view(query, expected):
    assert chosen_view(RequestFactory().get("/" + query)) == expected


@pytest.mark.story("U964")
def test_detail_switch_attributes(login, player, club, shop, always_open, stock):
    body = login(player).get(url("detail", club, shop.id)).content.decode()
    page = url("detail", club, shop.id)
    frag = url("stock_fragment", club, shop.id)
    assert 'id="shop-view-switch"' in body
    assert f'href="{page}?view=table"' in body
    assert f'hx-get="{frag}?view=table"' in body
    assert 'hx-target="#stock"' in body
    assert f'hx-push-url="{page}?view=table"' in body
    assert "hx-swap-oob" not in body.split('id="shop-view-switch"')[1].split(">")[0]
    toolbar = body.split('class="wm-shop-toolbar"')[1].split(">")[0]
    assert "hx-" not in toolbar


@pytest.mark.story("U964")
def test_fragment_returns_oob_switch(login, player, club, shop, always_open, stock):
    response = login(player).get(url("stock_fragment", club, shop.id) + "?view=table")
    body = response.content.decode()
    assert 'hx-swap-oob="true"' in body
    assert ">Show shelves<" in body
    assert "Showing table" in body
    assert response.cookies[COOKIE_NAME].value == TABLE


@pytest.mark.story("U964")
@pytest.mark.parametrize("query", ["", "?view=garbage"])
def test_fragment_without_valid_view_has_no_oob_switch(
    login, player, club, shop, always_open, stock, query
):
    body = login(player).get(url("stock_fragment", club, shop.id) + query).content.decode()
    assert "hx-swap-oob" not in body
