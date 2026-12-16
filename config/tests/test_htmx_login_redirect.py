"""Tests for HtmxLoginRedirectMiddleware (U445)."""

from urllib.parse import urlencode

import pytest
from django.test import Client, RequestFactory
from django.urls import reverse

from config.middleware import HtmxLoginRedirectMiddleware

pytestmark = [pytest.mark.story("U445"), pytest.mark.django_db]

HX = {"HTTP_HX_REQUEST": "true"}


def _url():
    return reverse("accounts:player_dashboard", args=["demo"])


def _expected(next_url):
    return reverse("login") + "?" + urlencode({"next": next_url})


def test_htmx_get_gets_hx_redirect_with_current_page():
    resp = Client().get(
        _url(), **HX, HTTP_HX_CURRENT_URL="http://testserver/c/demo/some/page/?tab=2"
    )
    assert resp.status_code == 200
    assert resp.content == b""
    assert resp["HX-Redirect"] == _expected("/c/demo/some/page/?tab=2")


def test_htmx_post_gets_hx_redirect_with_current_page():
    resp = Client().post(
        _url(), **HX, HTTP_HX_CURRENT_URL="http://testserver/c/demo/some/page/?tab=2"
    )
    assert resp.status_code == 200
    assert resp["HX-Redirect"] == _expected("/c/demo/some/page/?tab=2")


def test_htmx_without_current_url_uses_redirect_location():
    plain = Client().get(_url())
    resp = Client().get(_url(), **HX)
    assert resp.status_code == 200
    assert resp["HX-Redirect"] == plain["Location"]


def test_htmx_other_host_uses_redirect_location():
    plain = Client().get(_url())
    resp = Client().get(_url(), **HX, HTTP_HX_CURRENT_URL="http://evil.example/x/")
    assert resp["HX-Redirect"] == plain["Location"]


def test_plain_request_keeps_302():
    resp = Client().get(_url())
    assert resp.status_code == 302
    assert resp["Location"].startswith(reverse("login") + "?next=")
    assert "HX-Redirect" not in resp


def test_signed_in_htmx_unchanged(django_user_model):
    user = django_user_model.objects.create_user(email="u445@example.com", password="pw-12345-x")
    client = Client()
    client.force_login(user)
    resp = client.get(reverse("password_change"), **HX)
    assert "HX-Redirect" not in resp


def test_non_login_redirect_unchanged():
    from django.http import HttpResponseRedirect

    mw = HtmxLoginRedirectMiddleware(lambda request: HttpResponseRedirect("/elsewhere/"))
    resp = mw(RequestFactory().get("/x/", **HX))
    assert resp.status_code == 302
    assert "HX-Redirect" not in resp
