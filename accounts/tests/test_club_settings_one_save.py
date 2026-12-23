"""Tests for the one-save club settings page (U655)."""

import pytest
from django.urls import reverse

from accounts.features import FEATURES, feature_enabled, set_feature
from accounts.forms.club_settings import FeaturesForm
from character_build import hit_points
from character_build.ability_scores import rules_for
from items.models import ClubWeightSettings

pytestmark = [pytest.mark.django_db, pytest.mark.story("U655")]


def _url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def _post_data(club, **changes):
    """POST data for the whole page: the current state plus the change under test."""
    weight, _ = ClubWeightSettings.objects.get_or_create(club=club)
    data = {
        "form": "all",
        "timezone": club.timezone,
        "rules_edition": club.rules_edition,
        "starting_level": club.starting_level,
    }
    if club.require_starting_level:
        data["require_starting_level"] = "on"
    if weight.count_coin_weight:
        data["count_coin_weight"] = "on"
    if feature_enabled(club, "pets"):
        data["pet_sale_percent"] = club.pet_sale_percent
    for field in FeaturesForm(club):
        if field.value():
            data[field.name] = "on"
    rules = rules_for(club)
    for name in ("roll_on", "array_on", "point_buy_on", "free_on"):
        if getattr(rules, name):
            data[name] = "on"
    data["point_buy_budget"] = rules.point_buy_budget
    data["roll_formula"] = rules.roll_formula
    data["hit_point_method"] = hit_points.rule_for(club)
    data.update(changes)
    return data


def test_one_post_saves_timezone_rules_and_weight(club_admin, login, club):
    c = login(club_admin)
    other = "Europe/London" if club.timezone != "Europe/London" else "UTC"
    edition = "2014" if club.rules_edition != "2014" else "2024"
    data = _post_data(club, timezone=other, rules_edition=edition, count_coin_weight="on")
    r = c.post(_url(club), data)
    assert r.status_code == 302
    club.refresh_from_db()
    assert club.timezone == other
    assert club.rules_edition == edition
    assert ClubWeightSettings.objects.get(club=club).count_coin_weight is True


def test_error_in_one_part_saves_nothing(club_admin, login, club):
    c = login(club_admin)
    old = club.timezone
    other = "Europe/London" if old != "Europe/London" else "UTC"
    r = c.post(_url(club), _post_data(club, timezone=other, starting_level="0"))
    assert r.status_code == 200
    assert "Nothing was saved" in r.content.decode()
    club.refresh_from_db()
    assert club.timezone == old


def test_turning_a_feature_off_asks_to_confirm(club_admin, login, club):
    set_feature(club, "shops", True)
    c = login(club_admin)
    other = "Europe/London" if club.timezone != "Europe/London" else "UTC"
    data = _post_data(club, timezone=other)
    del data["feature_shops"]
    r = c.post(_url(club), data)
    assert r.status_code == 200
    assert 'id="features-confirm"' in r.content.decode()
    club.refresh_from_db()
    assert club.timezone != other
    assert feature_enabled(club, "shops")
    data["confirm"] = "1"
    assert c.post(_url(club), data).status_code == 302
    club.refresh_from_db()
    assert club.timezone == other
    assert not feature_enabled(club, "shops")


def test_page_has_one_primary_button_in_save_bar(club_admin, login, club):
    body = login(club_admin).get(_url(club)).content.decode()
    assert body.count("btn-primary") == 1
    bar = body[body.index("wm-save-bar") :]
    assert "btn-primary" in bar[: bar.index("</div>")]
    assert body.count('name="form" value="all"') == 1


def test_other_settings_links_follow_features(club_admin, login, club):
    c = login(club_admin)
    set_feature(club, "sessions", True)
    set_feature(club, "shops", True)
    body = c.get(_url(club)).content.decode()
    assert "Session settings (attendance points, default location)" in body
    assert reverse("shops:manage_list", args=[club.slug]) + "#street-settings" in body
    set_feature(club, "shops", False)
    body = c.get(_url(club)).content.decode()
    assert "Shop settings (street gaps)" not in body
    assert "Session settings" in body
    for key in [f.key for f in FEATURES if f.key in ("sessions", "shops")]:
        set_feature(club, key, False)
    body = c.get(_url(club)).content.decode()
    assert "Other settings" not in body


@pytest.mark.story("U1002")
def test_each_folded_section_ends_with_one_save(club_admin, login, club):
    from bs4 import BeautifulSoup

    set_feature(club, "pets", True)
    body = login(club_admin).get(_url(club)).content.decode()
    soup = BeautifulSoup(body, "html.parser")
    form = soup.select_one("#club-settings-form")
    folds = soup.select("[data-wm-phone-fold]")
    assert len(folds) == 8
    for fold in folds:
        buttons = fold.select("button[data-wm-section-save]")
        assert len(buttons) == 1
        button = buttons[0]
        assert form in button.parents
        assert button["type"] == "submit"
        assert not button.has_attr("name")
        assert button.get_text(strip=True) == "Save"
        assert (
            fold.select_one(".wm-card-body")
            .find_all(recursive=False)[-1]
            .find("button", attrs={"data-wm-section-save": True})
        )
    assert len(soup.select("button[data-wm-section-save]")) == 8
    assert body.count("btn-primary") == 1
    assert len(form.select(".wm-save-bar")) == 1
