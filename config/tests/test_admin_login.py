"""The admin login sends people to the normal sign-in page."""

import pytest
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.story("U400")]


def test_get_redirects_to_sign_in_with_admin_next(client):
    resp = client.get("/admin/login/")
    assert resp.status_code == 302
    assert resp.url == reverse("login") + "?next=/admin/"


def test_safe_next_is_kept(client):
    resp = client.get("/admin/login/?next=/admin/items/item/")
    assert resp.url == reverse("login") + "?next=/admin/items/item/"


def test_unsafe_next_falls_back_to_admin_index(client):
    resp = client.get("/admin/login/?next=https://evil.example/")
    assert resp.url == reverse("login") + "?next=/admin/"


def test_post_never_signs_in(client, site_admin):
    resp = client.post("/admin/login/", {"username": site_admin.email, "password": "pw"})
    assert resp.status_code == 302
    assert resp.url == reverse("login") + "?next=/admin/"
    assert "_auth_user_id" not in client.session


def test_full_flow_ends_on_admin_index(client, site_admin):
    resp = client.get("/admin/", follow=True)
    assert resp.redirect_chain[-1][0] == reverse("login") + "?next=/admin/"
    resp = client.post(
        reverse("login"),
        {"username": site_admin.email, "password": "pw", "next": "/admin/"},
    )
    assert resp.status_code == 302
    assert resp.url == "/admin/"
    assert client.get("/admin/").status_code == 200


def test_signed_in_site_admin_goes_to_admin(site_admin, login):
    client = login(site_admin)
    resp = client.get("/admin/login/")
    assert resp.status_code == 302
    assert resp.url == "/admin/"


def test_signed_in_player_is_refused(player, login):
    client = login(player)
    assert client.get("/admin/").status_code == 302
    assert client.get("/admin/login/").status_code == 403
