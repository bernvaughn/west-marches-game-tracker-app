import datetime
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client
from django.urls import reverse
from django.utils import timezone


@pytest.mark.story("U94")
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["about", "plans"])
def test_pages_public(name):
    assert Client().get(reverse(name)).status_code == 200


@pytest.mark.story("U94")
@pytest.mark.django_db
def test_login_links_to_pages():
    body = Client().get(reverse("login")).content.decode()
    assert reverse("about") in body and reverse("plans") in body


@pytest.mark.story("U94")
def test_no_payment_code():
    root = Path(settings.BASE_DIR)
    for rel in [
        "config/plans.py",
        "accounts/views/public.py",
        "templates/public/about.html",
        "templates/public/plans.html",
    ]:
        text = (root / rel).read_text().lower()
        for bad in ("stripe", "paypal", "checkout", "<form", "card number"):
            assert bad not in text, (rel, bad)
    assert not [a for a in settings.INSTALLED_APPS if "stripe" in a or "paypal" in a]


@pytest.mark.story("U96")
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["about", "plans", "login", "logout"])
def test_footer_on_public_pages(name, player, login):
    if name == "logout":
        body = login(player).post(reverse("logout"), follow=True).content.decode()
    else:
        body = Client().get(reverse(name)).content.decode()
    # Copyright text
    assert f"© {timezone.localdate().year} Vaughn Bernard" in body
    # Credit text with link
    assert "Designed by Vaughn Bernard, built by" in body
    assert 'href="https://codeherder.com/"' in body
    # Ko-fi support link on public pages
    assert 'href="https://ko-fi.com/S3O12AYUQM"' in body
    assert "Buy me a coffee" in body
    # No CSP-blocked Ko-fi widget snippet
    assert "storage.ko-fi.com" not in body
    assert "kofiwidget2" not in body
    # About and Plans links on public pages
    assert reverse("about") in body
    assert reverse("plans") in body


@pytest.mark.story("U96")
@pytest.mark.django_db
def test_footer_on_club_pages(club, player, login):
    c = login(player)
    # Follow redirect for club_home (players go to dashboard)
    for url in (reverse("club_home", args=[club.slug]), reverse("items:index", args=[club.slug])):
        r = c.get(url, follow=True)
        assert r.status_code == 200
        body = r.content.decode()
        # Copyright text
        assert f"© {timezone.localdate().year} Vaughn Bernard" in body
        # Credit text with link
        assert "Designed by Vaughn Bernard, built by" in body
        assert 'href="https://codeherder.com/"' in body
        # Ko-fi support link on club pages
        assert 'href="https://ko-fi.com/S3O12AYUQM"' in body
        assert "Buy me a coffee" in body
        # About and Plans links should NOT be on club pages
        assert reverse("about") not in body
        assert reverse("plans") not in body


@pytest.mark.story("U96")
@pytest.mark.django_db
def test_footer_on_signin_page():
    body = Client().get(reverse("login")).content.decode()
    # Copyright text
    assert f"© {timezone.localdate().year} Vaughn Bernard" in body
    # Credit text with link
    assert "Designed by Vaughn Bernard, built by" in body
    assert 'href="https://codeherder.com/"' in body
    # Ko-fi support link on sign-in page
    assert 'href="https://ko-fi.com/S3O12AYUQM"' in body
    assert "Buy me a coffee" in body
    # About and Plans links on sign-in page (public page)
    assert reverse("about") in body
    assert reverse("plans") in body


@pytest.mark.story("U94")
def test_pages_show_no_club_data(club, other_club, player, login):
    c = login(player)
    for name in ("about", "plans"):
        main = c.get(reverse(name)).content.decode().split("<main", 1)[1].split("</main>")[0]
        assert club.name not in main and other_club.name not in main


@pytest.mark.django_db
@pytest.mark.story("U334")
def test_about_shows_both_srd_credits_signed_out():
    html = Client().get(reverse("about")).content.decode()
    assert "System Reference Document 5.1" in html
    assert "System Reference Document 5.2.1" in html
    assert "https://dnd.wizards.com/resources/systems-reference-document" in html
    assert "https://www.dndbeyond.com/srd" in html


@pytest.mark.story("U2465")
@pytest.mark.django_db
def test_footer_year_follows_the_date(monkeypatch):
    monkeypatch.setattr(
        "accounts.context_processors.timezone.localdate", lambda: datetime.date(2031, 5, 1)
    )
    body = Client().get(reverse("login")).content.decode()
    assert "© 2031 Vaughn Bernard" in body
