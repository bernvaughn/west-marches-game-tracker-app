# ruff: noqa: F811
"""Tests for the live preview on the Choices page."""

import pytest
from django.urls import reverse
from django.utils.html import strip_tags

from character_ac.tests.factories import set_method
from character_build.models import CharacterChoice, CharacterChoiceChange
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import hero  # noqa: F401
from character_options.models import OptionFeature
from spells.tests.factories import wizard_class

PREVIEW = "U781"
CLEANUP = "U782"
HINT = "Choose both parts to see the result"


def _url(club, character):
    return reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})


def _body(hero, feat, **extra):
    prefix = f"pick-{hero.slot_feature.pk}-0"
    data = {f"{prefix}-value": str(feat.pk)}
    data.update({f"{prefix}-{k}": v for k, v in extra.items()})
    return data


@pytest.mark.django_db
@pytest.mark.story(PREVIEW)
def test_preview_shows_description_effects_and_numbers_and_writes_nothing(
    club,
    hero,
    player,
    login,
):
    tough = factories.tough(club, description="You are hardy.")
    data = _body(hero, tough)
    data["preview"] = f"{hero.slot_feature.pk}-0"
    resp = login(player).post(_url(club, hero), data, HTTP_HX_REQUEST="true")
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "You are hardy." in body
    assert "Max HP +2 per level" in body
    assert "Max HP: 20 → 26" in strip_tags(body)
    assert "<mark>26</mark>" in body
    assert "What it gives you" in body
    assert "Confirm" in body
    assert not CharacterChoice.objects.exists()
    assert not CharacterChoiceChange.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(PREVIEW)
def test_preview_of_asi_shows_parts_and_the_score_change(club, hero, player, login):
    asi = factories.asi_feat(club)
    data = _body(hero, asi, **{"part-e1-0": "strength", "part-e1-1": "strength"})
    data["preview"] = f"{hero.slot_feature.pk}-0"
    response = login(player).post(_url(club, hero), data, HTTP_HX_REQUEST="true")
    body = response.content.decode()
    assert response.status_code == 200
    assert f'id="slot-{hero.slot_feature.pk}-0-live"' in body
    assert "Strength: 18 (+4) → 20 (+5)" in strip_tags(body)
    assert "Strength save: +4 → +5" in strip_tags(body)
    assert "<mark>20 (+5)</mark>" in body
    assert "Strength +2" in body
    assert body.count("+1 to 2 abilities, at most +2 to one, max 20") == 1
    assert "Part 2 of 2" in body
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(PREVIEW)
def test_confirm_saves_what_was_previewed(club, hero, player, login):
    tough = factories.tough(club)
    data = _body(hero, tough)
    data["action"] = "save"
    resp = login(player).post(_url(club, hero), data)
    assert resp.status_code == 302
    assert CharacterChoice.objects.get().feat == tough


@pytest.mark.django_db
@pytest.mark.story(PREVIEW)
def test_preview_of_an_unknown_card_is_not_found(club, hero, player, login):
    resp = login(player).post(_url(club, hero), {"preview": "999-0"})
    assert resp.status_code == 404


@pytest.mark.django_db
@pytest.mark.story(PREVIEW)
@pytest.mark.parametrize(
    ("ability", "rows"),
    [
        ("constitution", ("Max HP: 20 → 23", "Constitution save: +2 → +3")),
        ("dexterity", ("AC: 12 → 13", "Stealth: +2 → +3")),
        ("intelligence", ("Spell save DC (Wizard): 12 → 13", "Spell attack (Wizard): +4 → +5")),
    ],
)
def test_asi_previews_derived_numbers(club, hero, player, login, ability, rows):
    wizard = wizard_class(club)
    hero.class_option = wizard
    hero.rules_edition = wizard.edition
    hero.intelligence = hero.constitution = 14
    hero.save()
    hero.slot_feature = OptionFeature.objects.create(
        club=club,
        character_class=wizard,
        name="Feat slot",
        level=1,
        choice_kind="feat",
        choice_count=1,
    )
    set_method(hero, "worked")
    asi = factories.asi_feat(club)
    data = _body(hero, asi, **{"part-e1-0": ability, "part-e1-1": ability})
    data["preview"] = f"{hero.slot_feature.pk}-0"
    response = login(player).post(_url(club, hero), data, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    body = strip_tags(response.content.decode())
    for row in rows:
        assert row in body


@pytest.mark.django_db
@pytest.mark.story(CLEANUP)
@pytest.mark.parametrize(("submit", "status"), [("preview", 200), ("action", 400)])
def test_incomplete_parts_show_hint_without_error(club, hero, player, login, submit, status):
    asi = factories.asi_feat(club)
    data = _body(hero, asi, **{"part-e1-0": "strength"})
    data[submit] = f"{hero.slot_feature.pk}-0" if submit == "preview" else "save"
    response = login(player).post(_url(club, hero), data)
    body = response.content.decode()
    assert response.status_code == status
    assert HINT in body
    assert "alert-danger" not in body
    assert "the choice is not complete" not in body
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(CLEANUP)
def test_confirm_precedes_secondary_action_on_open_and_waiting_cards(club, hero, player, login):
    factories.asi_feat(club)
    client = login(player)
    url = _url(club, hero)
    body = client.get(url).content.decode()
    assert 'name="preview"' not in body
    assert "alert-danger" not in body
    assert HINT not in body
    assert body.index(">Confirm</button>") < body.index(">Decide later</button>")
    body = client.post(url, {"defer": f"{hero.slot_feature.pk}-0"}).content.decode()
    assert body.index(">Confirm</button>") < body.index(">Put back</button>")


@pytest.mark.django_db
@pytest.mark.story(PREVIEW)
@pytest.mark.parametrize(("submit", "status"), [("preview", 200), ("action", 400)])
def test_changing_feat_discards_parts_from_the_old_feat(club, hero, player, login, submit, status):
    old_feat = factories.asi_feat(club)
    old_feat.name = "Other ability increase"
    old_feat.save(update_fields=["name"])
    asi = factories.asi_feat(club)
    data = _body(
        hero,
        asi,
        **{"parts-for": str(old_feat.pk), "part-e1-0": "strength", "part-e1-1": "strength"},
    )
    data[submit] = f"{hero.slot_feature.pk}-0" if submit == "preview" else "save"
    response = login(player).post(_url(club, hero), data, HTTP_HX_REQUEST="true")
    assert response.status_code == status
    assert HINT in response.content.decode()
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(CLEANUP)
def test_confirm_over_the_cap_still_shows_an_error(club, hero, player, login):
    hero.strength = 19
    hero.save(update_fields=["strength"])
    asi = factories.asi_feat(club)
    data = _body(hero, asi, **{"part-e1-0": "strength", "part-e1-1": "strength"})
    response = login(player).post(_url(club, hero), {**data, "action": "save"})
    assert response.status_code == 400
    assert "wm-field-error" in response.content.decode()
    assert "Strength would pass 20" in response.content.decode()
    assert not CharacterChoice.objects.exists()
