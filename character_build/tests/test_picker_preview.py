# ruff: noqa: F811
"""Tests for the Preview button on the choices page."""

import pytest
from django.urls import reverse

from character_build.models import CharacterChoice, CharacterChoiceChange
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import hero  # noqa: F401

PREVIEW = "U631"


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
    resp = login(player).post(_url(club, hero), data)
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "You are hardy." in body
    assert "Max HP +2 per level" in body
    assert "Max HP: 20 → 26" in body.replace("&rarr;", "→")
    assert "Confirm" in body
    assert not CharacterChoice.objects.exists()
    assert not CharacterChoiceChange.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(PREVIEW)
def test_preview_of_asi_shows_parts_and_the_score_change(club, hero, player, login):
    asi = factories.asi_feat(club)
    data = _body(hero, asi, **{"part-e1-0": "strength", "part-e1-1": "strength"})
    data["preview"] = f"{hero.slot_feature.pk}-0"
    body = login(player).post(_url(club, hero), data).content.decode().replace("&rarr;", "→")
    assert "Strength: 18 → 20" in body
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
