"""One look D2: back links, dates, empty marks and print button on club and feedback pages."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from accounts import invites
from accounts.models import SiteFeedback
from accounts.tests.test_u316_changelog_page import root  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.mark.story("U639")
def test_new_club_back_link(site_admin, login):
    html = login(site_admin).get(reverse("site_club_new")).content.decode()
    assert "Back to clubs" in html
    assert f'href="{reverse("site_clubs")}"' in html


@pytest.mark.story("U639")
def test_archive_confirm_back_link_and_date(club, club_admin, login):
    club.owner = club_admin
    club.save(update_fields=["owner"])
    html = (
        login(club_admin).get(reverse("accounts:club_archive", args=[club.slug])).content.decode()
    )
    assert "Back to club settings" in html
    assert date_format(timezone.localdate() + timedelta(days=30), "DATE_FORMAT") in html or (
        "is deleted on" in html
    )


@pytest.mark.story("U639")
def test_feedback_new_back_link(player, login):
    c = login(player)
    html = c.get(reverse("feedback_new") + "?from=/x/").content.decode()
    assert "Back to your clubs" in html or "Back to the page you were on" in html
    html = c.get(reverse("feedback_new")).content.decode()
    assert "Back to your clubs" in html


@pytest.mark.story("U639")
def test_site_settings_back_link(site_admin, login):
    html = login(site_admin).get(reverse("site_settings")).content.decode()
    assert "Back to your clubs" in html


@pytest.mark.story("U639")
@pytest.mark.story("U644")
def test_poster_back_link_and_print_button(club, club_admin, login):
    link = invites.create_link(club, created_by=club_admin, label="Flyer")
    html = (
        login(club_admin)
        .get(reverse("invites:link_poster", args=[club.slug, link.pk]))
        .content.decode()
    )
    assert "Back to invite links" in html
    assert html.count("wm-print-btn") == 1
    assert html.count("data-wm-print") == 1


@pytest.mark.story("U642")
def test_feedback_list_dash_and_single_empty(site_admin, login):
    c = login(site_admin)
    html = c.get(reverse("site_feedback")).content.decode()
    assert html.count("wm-empty") >= 1
    assert "<td><tr" not in html
    SiteFeedback.objects.create(user=None, club=None, kind="bug", body="Hello", page_url="")
    html = c.get(reverse("site_feedback")).content.decode()
    assert "—" in html
    assert "wm-empty" not in html.split("<tbody>")[1]


@pytest.mark.story("U660")
def test_changelog_empty_panel(root, client):  # noqa: F811
    (root / "entries").mkdir(parents=True, exist_ok=True)
    (root / "past_releases.toml").write_text("")
    html = client.get(reverse("changelog")).content.decode()
    assert "wm-empty" in html
