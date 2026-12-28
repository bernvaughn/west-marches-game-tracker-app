"""Each Club settings fold shows its saved value on the closed fold."""

import re

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from accounts.features import FEATURES, feature_switch_on, set_feature
from accounts.tests.test_club_settings_one_save import _post_data

pytestmark = [pytest.mark.django_db, pytest.mark.story("STORY")]


def _url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def _value(response, title):
    soup = BeautifulSoup(response.content.decode(), "html.parser")
    for h2 in soup.select("h2.wm-card-title"):
        if h2.get_text(" ", strip=True).startswith(title):
            return h2.select_one(".wm-phone-fold-value").get_text(strip=True)
    raise AssertionError(f"No fold titled {title}")


def test_time_zone_value(club, club_admin_client):
    club.timezone = "America/New_York"
    club.save()
    assert _value(club_admin_client.get(_url(club)), "Time zone") == "America/New_York"


def test_rules_edition_value(club, club_admin_client):
    club.rules_edition = "2014"
    club.save()
    assert _value(club_admin_client.get(_url(club)), "Rules edition") == "2014 rules (SRD 5.1)"


def test_starting_level_value(club, club_admin_client):
    club.starting_level = 1
    club.require_starting_level = False
    club.save()
    assert _value(club_admin_client.get(_url(club)), "Starting level") == "Level 1"
    club.starting_level = 3
    club.require_starting_level = True
    club.save()
    assert _value(club_admin_client.get(_url(club)), "Starting level") == "Level 3, required"


def test_features_value_counts_switches(club, club_admin_client):
    key = FEATURES[0].key
    set_feature(club, key, True)
    before = _value(club_admin_client.get(_url(club)), "Features")
    assert re.fullmatch(r"\d+ of \d+ on", before)
    set_feature(club, key, False)
    assert feature_switch_on(club, key) is False
    after = _value(club_admin_client.get(_url(club)), "Features")
    assert int(after.split()[0]) == int(before.split()[0]) - 1


def test_value_updates_after_save(club, club_admin_client):
    other = "Europe/London" if club.timezone != "Europe/London" else "UTC"
    r = club_admin_client.post(_url(club), _post_data(club, timezone=other), follow=True)
    assert _value(r, "Time zone") == other


def test_failed_save_shows_saved_value(club, club_admin_client):
    club.starting_level = 2
    club.save()
    r = club_admin_client.post(_url(club), _post_data(club, starting_level=99))
    assert r.status_code == 200
    assert _value(r, "Starting level") == "Level 2"
