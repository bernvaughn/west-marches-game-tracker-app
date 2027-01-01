"""One look W: "Sign in" and "Sign out" replace "Log in" and "Log out"."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

pytestmark = [pytest.mark.django_db, pytest.mark.story("U661")]


def test_login_page_says_sign_in(client):
    html = client.get(reverse("login")).content.decode()
    assert "Sign in" in html
    assert "Log in" not in html


def test_logged_out_page(player, login):
    html = login(player).post(reverse("logout"), follow=True).content.decode()
    assert "Signed out" in html
    assert "Sign in again" in html
    assert "Log in" not in html


def test_side_menu_says_sign_out(player, login):
    html = login(player).get("/clubs/").content.decode()
    assert "Sign out" in html
    assert "Log out" not in html


@pytest.mark.parametrize("name", ["plans", "about"])
def test_public_pages_say_sign_in(client, name):
    html = client.get(reverse(name)).content.decode()
    assert "Sign in" in html
    assert "Log in" not in html


@pytest.mark.parametrize("template", ["mail/security_upgraded.html", "mail/security_upgraded.txt"])
def test_security_email_wording(template):
    text = render_to_string(template, {})
    assert "sign in" in text
    assert "log in" not in text
