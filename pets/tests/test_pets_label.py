"""The Corral page is now called Pets and lives at pets/mine/ (U561)."""

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import reverse

from accounts import navigation
from accounts.features import FEATURES_BY_KEY

pytestmark = [pytest.mark.django_db, pytest.mark.story("U561")]


def test_pets_page_is_at_mine(club, player, character, login):
    url = reverse("pets:corral", args=[club.slug])
    assert url.endswith("/pets/mine/")
    response = login(player).get(url)
    assert response.status_code == 200


def test_old_corral_path_redirects_with_query(club, player, login):
    new = reverse("pets:corral", args=[club.slug])
    response = login(player).get(new.replace("mine/", "corral/") + "?character=7")
    assert response.status_code == 301
    assert response["Location"] == new + "?character=7"


def test_page_says_pets_not_corral(club, player, character, login):
    html = login(player).get(reverse("pets:corral", args=[club.slug])).content.decode()
    assert "Pets · " in html
    assert "Corral" not in html


def test_menu_entry_reads_my_pets(club, player):
    request = RequestFactory().get(f"/c/{club.slug}/")
    request.user = player
    request.club = club
    request.membership = club.memberships.filter(user=player).first()
    links = [link for group in navigation.entries_for(request).values() for link in group]
    mine = [link for link in links if link.url_name == "pets:corral"]
    assert [link.label for link in mine] == ["My pets"]


def test_feature_text_and_sheet_link(club):
    assert "Corral" not in FEATURES_BY_KEY["pets"].hides
    html = render_to_string("pets/_sheet_panel.html", {"pet": None, "club": club})
    assert "See my pets" in html
    assert "corral" not in html.lower().replace("pets/mine", "")
