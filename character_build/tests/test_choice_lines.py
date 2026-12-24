"""Tests for plain lines and rule labels on the pick screens."""

import pytest
from django.urls import reverse

from character_build import views_deck
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature

pytestmark = pytest.mark.django_db


@pytest.fixture
def cls(club, character):
    c = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = c
    character.level = 3
    character.save()
    return c


def _feature(club, cls, **kw):
    return OptionFeature.objects.create(
        club=club, character_class=cls, level=1, choice_count=1, **kw
    )


def _feats(club, count=10):
    Feat.objects.create(
        club=club,
        name="Alert",
        description="Long text. More.",
        plain_line="You act sooner in a fight.",
        rule_label="Proficiency bonus to Initiative",
    )
    for i in range(count):
        Feat.objects.create(club=club, name=f"Filler {i}", plain_line=f"Filler line {i}.")


@pytest.mark.story("U943")
def test_choices_page_lists_feat_lines(club, character, cls, player, login):
    _feature(club, cls, name="Boost", choice_kind="feat")
    _feats(club, 2)
    url = reverse("character_build:choices", args=[club.slug, character.pk])
    body = login(player).get(url).content.decode()
    assert "What each one does" in body
    assert "You act sooner in a fight." in body
    assert "Proficiency bonus to Initiative" in body


@pytest.mark.story("U943")
def test_choices_page_lists_fighting_style_lines(club, character, cls, player, login):
    feature = _feature(club, cls, name="Fighting Style", choice_kind="option")
    FeatureOption.objects.create(
        feature=feature,
        name="Archery",
        description="Long text.",
        plain_line="You hit more often with bows.",
        rule_label="+2 to ranged attacks",
    )
    FeatureOption.objects.create(feature=feature, name="Plain", description="No line.")
    url = reverse("character_build:choices", args=[club.slug, character.pk])
    body = login(player).get(url).content.decode()
    assert "You hit more often with bows." in body
    assert "+2 to ranged attacks" in body
    assert "What each one does" not in body


@pytest.mark.story("U943")
def test_deck_long_list_shows_feat_lines(club, character, cls, player, login, monkeypatch):
    feature = _feature(club, cls, name="Boost", choice_kind="feat")
    _feats(club, 2)
    monkeypatch.setattr(views_deck, "_hand_options", lambda *a, **k: None)
    url = reverse("character_build:choices_pick", args=[club.slug, character.pk, feature.pk])
    body = login(player).get(url).content.decode()
    assert "What each one does" in body
    assert "You act sooner in a fight." in body
    assert "Proficiency bonus to Initiative" in body


@pytest.mark.story("U943")
def test_deck_hand_still_shows_lines(club, character, cls, player, login):
    feature = _feature(club, cls, name="Style", choice_kind="option")
    FeatureOption.objects.create(
        feature=feature,
        name="Archery",
        plain_line="You hit more often with bows.",
        rule_label="+2 to ranged attacks",
    )
    url = reverse("character_build:choices_pick", args=[club.slug, character.pk, feature.pk])
    body = login(player).get(url).content.decode()
    assert "You hit more often with bows." in body
    assert "+2 to ranged attacks" in body
