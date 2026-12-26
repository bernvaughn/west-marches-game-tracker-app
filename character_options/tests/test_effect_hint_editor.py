"""Tests for the effect hint on the feature and feat editors."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass, Feat, OptionFeature
from character_options.tests.test_effects_admin import rows

HX = {"HTTP_HX_REQUEST": "true"}
TEXT = "Your base AC is 10 + your Dexterity modifier + your Charisma modifier."
AC_ROW = {
    "target": "ac_base",
    "amount": "ability_mod",
    "ability": "charisma",
    "condition": "no_armor",
}


def feature_url(name, club, source, *args):
    return reverse(
        f"character_options:feature_{name}", args=[club.slug, "classes", source.pk, *args]
    )


def feat_url(name, club, *args):
    return reverse(f"character_options:feat_{name}", args=[club.slug, *args])


@pytest.fixture
def source(club):
    return CharacterClass.objects.create(club=club, name="Bard")


@pytest.fixture
def feature(club, source):
    return OptionFeature.objects.create(
        club=club, character_class=source, name="Unarmored", level=1, description=TEXT
    )


@pytest.fixture
def feat(club):
    return Feat.objects.create(club=club, name="Dancer", description=TEXT)


def feature_post(*effect_rows, **extra):
    data = {"name": "Unarmored", "level": "1", "description": TEXT, "edition": ""}
    data.update(rows(*effect_rows))
    data.update(extra)
    return data


def feat_post(*effect_rows, **extra):
    data = {"name": "Dancer", "category": "general", "description": TEXT}
    data.update(rows(*effect_rows))
    data.update(extra)
    return data


@pytest.mark.django_db
@pytest.mark.story("U1750")
def test_feature_page_shows_hint(club, club_admin, login, source, feature):
    page = login(club_admin).get(feature_url("edit", club, source, feature.pk))
    html = page.content.decode()
    assert "Add this effect" in html
    assert 'name="effect_hint_apply" value="ac_base"' in html
    assert "Dismiss" in html
    assert "10 + your Dexterity modifier + your Charisma modifier" in html


@pytest.mark.django_db
@pytest.mark.story("U1750")
def test_create_form_hides_dismiss(club, club_admin, login, source):
    c = login(club_admin)
    r = c.post(feature_url("create", club, source), feature_post(effect_hint_apply="ac_base"))
    html = r.content.decode()
    assert r.status_code == 200
    assert "effect_hint_dismiss" not in html
    assert not OptionFeature.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U1751")
def test_apply_fills_a_row_and_saves_nothing(club, club_admin, login, source, feature):
    c = login(club_admin)
    r = c.post(
        feature_url("edit", club, source, feature.pk), feature_post(effect_hint_apply="ac_base")
    )
    html = r.content.decode()
    assert r.status_code == 200
    assert "Add this effect" not in html
    assert 'name="effects-0-target"' in html
    assert '<option value="ac_base" selected>' in html
    feature.refresh_from_db()
    assert feature.effects == []
    saved = c.post(feature_url("edit", club, source, feature.pk), feature_post(AC_ROW))
    assert saved.status_code == 302
    feature.refresh_from_db()
    assert feature.effects[0]["target"] == "ac_base"
    page = c.get(feature_url("edit", club, source, feature.pk))
    assert "Add this effect" not in page.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1751")
def test_apply_keeps_posted_edits_and_ignores_an_unknown_key(
    club, club_admin, login, source, feature
):
    c = login(club_admin)
    url = feature_url("edit", club, source, feature.pk)
    r = c.post(url, feature_post(effect_hint_apply="bogus", name="Edited"))
    html = r.content.decode()
    assert 'value="Edited"' in html
    assert '<option value="ac_base" selected>' not in html
    assert "Add this effect" in html


@pytest.mark.django_db
@pytest.mark.story("U1751")
def test_apply_with_full_rows_shows_a_message(club, club_admin, login, source, feature):
    full = [{"target": "speed", "value": str(n + 1)} for n in range(8)]
    r = login(club_admin).post(
        feature_url("edit", club, source, feature.pk),
        feature_post(*full, effect_hint_apply="ac_base"),
    )
    assert r.status_code == 200
    assert "effect rows are in use" in r.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1752")
def test_matching_effect_hides_the_hint(club, club_admin, login, source, feature):
    feature.effects = [
        {
            "id": "e1",
            "target": "ac_base",
            "key": "",
            "amount": "ability_mod",
            "value": 0,
            "ability": "charisma",
            "cap": None,
            "condition": "no_armor",
        }
    ]
    feature.save()
    page = login(club_admin).get(feature_url("edit", club, source, feature.pk))
    assert "Add this effect" not in page.content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1753")
def test_dismiss_persists_and_keeps_edits(club, club_admin, login, source, feature):
    c = login(club_admin)
    url = feature_url("edit", club, source, feature.pk)
    r = c.post(url, feature_post(effect_hint_dismiss="ac_base", name="Edited"))
    assert r.status_code == 200
    assert 'value="Edited"' in r.content.decode()
    assert "Add this effect" not in r.content.decode()
    feature.refresh_from_db()
    assert feature.effect_hints_dismissed == ["ac_base"]
    assert feature.name == "Unarmored"
    assert "Add this effect" not in c.get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1753")
def test_dismiss_ignores_a_key_the_text_does_not_give(club, club_admin, login, source, feature):
    login(club_admin).post(
        feature_url("edit", club, source, feature.pk), feature_post(effect_hint_dismiss="bogus")
    )
    feature.refresh_from_db()
    assert feature.effect_hints_dismissed == []


@pytest.mark.django_db
@pytest.mark.story("U1754")
def test_feat_modal_shows_hint_and_applies(club, club_admin, login, feat):
    c = login(club_admin)
    url = feat_url("edit", club, feat.pk)
    assert "Add this effect" in c.get(url, **HX).content.decode()
    r = c.post(url, feat_post(effect_hint_apply="ac_base"), **HX)
    html = r.content.decode()
    assert r.status_code == 200
    assert "Add this effect" not in html
    assert '<option value="ac_base" selected>' in html
    feat.refresh_from_db()
    assert feat.effects == []


@pytest.mark.django_db
@pytest.mark.story("U1754")
def test_feat_modal_dismiss(club, club_admin, login, feat):
    c = login(club_admin)
    url = feat_url("edit", club, feat.pk)
    r = c.post(url, feat_post(effect_hint_dismiss="ac_base"), **HX)
    assert r.status_code == 200
    feat.refresh_from_db()
    assert feat.effect_hints_dismissed == ["ac_base"]
    assert "Add this effect" not in c.get(url, **HX).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U1754")
def test_feat_create_modal_hides_dismiss(club, club_admin, login):
    r = login(club_admin).post(
        feat_url("create", club), feat_post(effect_hint_apply="ac_base"), **HX
    )
    html = r.content.decode()
    assert r.status_code == 200
    assert "effect_hint_dismiss" not in html
    assert not Feat.objects.exists()


@pytest.mark.browser
@pytest.mark.story("U1754")
def test_feat_modal_saves_after_add_this_effect(
    transactional_db, live_server, club, club_admin, login, feat
):
    from playwright.sync_api import expect, sync_playwright

    session_id = login(club_admin).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(
                live_server.url + reverse("character_options:feat_list", args=[club.slug])
            ).ok
            page.locator(f'[hx-get="{feat_url("edit", club, feat.pk)}"]').first.click()
            modal = page.locator("#app-modal .modal-content")
            modal.get_by_role("button", name="Add this effect").click()
            expect(modal.get_by_role("button", name="Add this effect")).to_have_count(0)
            modal.get_by_role("button", name="Save").click()
            expect(page.locator("#app-modal .modal-content form")).to_have_count(0)
        finally:
            browser.close()
    feat.refresh_from_db()
    assert feat.effects[0]["target"] == "ac_base"


@pytest.mark.browser
@pytest.mark.story("U1751")
def test_enter_in_name_saves_the_feature(
    transactional_db, live_server, club, club_admin, login, source, feature
):
    from playwright.sync_api import sync_playwright

    session_id = login(club_admin).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            assert page.goto(live_server.url + feature_url("edit", club, source, feature.pk)).ok
            page.locator("form.wm-form #id_name").fill("Renamed")
            page.locator("form.wm-form #id_name").press("Enter")
            page.wait_for_load_state()
        finally:
            browser.close()
    feature.refresh_from_db()
    assert feature.name == "Renamed"
    assert feature.effects == []
