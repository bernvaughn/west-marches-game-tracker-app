"""Tests for option cards."""

from types import SimpleNamespace

import pytest

from character_build import choices, option_cards
from character_build.deck import build_deck
from character_build.option_cards import card_options, first_sentence
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature, Subclass


def _feature(club, cls, **kw):
    return OptionFeature.objects.create(club=club, character_class=cls, level=1, **kw)


@pytest.fixture
def cls(club, character):
    c = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = c
    character.level = 3
    character.save()
    return c


def _card(character, feature):
    return next(c for c in build_deck(character) if c.feature == feature)


@pytest.mark.story("U943")
def test_first_sentence():
    assert first_sentence("") == ""
    assert first_sentence("One. Two.") == "One."
    assert first_sentence("Use e.g. this.") == "Use e.g."
    assert first_sentence("No stop here") == "No stop here"
    assert len(first_sentence("word " * 100)) <= 160


@pytest.mark.django_db
@pytest.mark.story("U943")
def test_feat_keys_match_allowed_values(club, character, cls):
    f = _feature(club, cls, name="Boost", choice_kind="feat", choice_count=1)
    Feat.objects.create(club=club, name="Alert", description="Be quick. More.")
    Feat.objects.create(club=club, name="Tough", plain_line="Hardy.", rule_label="HP")
    card = _card(character, f)
    options = card_options(character, card)
    allowed = choices.allowed_values(character, f, slot=0)
    assert [o.key for o in options] == [a.key for a in allowed]
    by_name = {o.name: o for o in options}
    assert by_name["Alert"].plain_line == "Be quick."
    assert by_name["Tough"].plain_line == "Hardy."
    assert by_name["Tough"].rule_label == "HP"
    assert all(o.group == ("general", "General") for o in options)


@pytest.mark.django_db
@pytest.mark.story("U945")
def test_good_first_pick_from_flag_and_recommended(club, character, cls):
    f = _feature(
        club, cls, name="Style", choice_kind="option", choice_count=1, recommended_pick="DUEL"
    )
    FeatureOption.objects.create(feature=f, name="Duel")
    FeatureOption.objects.create(feature=f, name="Archery", good_first_pick=True)
    FeatureOption.objects.create(feature=f, name="Defense")
    options = card_options(character, _card(character, f))
    assert {o.name: o.good_first_pick for o in options} == {
        "Duel": True,
        "Archery": True,
        "Defense": False,
    }


@pytest.mark.django_db
@pytest.mark.story("U943")
def test_subclass_and_skill_cards(club, character, cls, monkeypatch):
    sub = _feature(club, cls, name="Path", choice_kind="subclass", choice_count=1)
    Subclass.objects.create(club=club, character_class=cls, name="Champion")
    skill = _feature(club, cls, name="Train", choice_kind="skill", choice_count=1)
    monkeypatch.setitem(option_cards.SKILL_LINES, "arcana", ("Magic lore.", "Intelligence"))
    for feature in (sub, skill):
        options = card_options(character, _card(character, feature))
        allowed = choices.allowed_values(character, feature, slot=0)
        assert [o.key for o in options] == [a.key for a in allowed]
    arcana = next(o for o in options if o.key == "arcana")
    assert (arcana.plain_line, arcana.rule_label) == ("Magic lore.", "Intelligence")


@pytest.mark.story("U943")
def test_mastery_card_shows_filled_mastery_label(monkeypatch):
    item = SimpleNamespace(name="Longsword", mastery="sap", pk=1, weapon_category="simple_melee")
    value = choices.AllowedValue("1", "Longsword (Sap)", item)
    feature = SimpleNamespace(choice_kind="mastery", recommended_pick="")
    monkeypatch.setattr(choices, "allowed_values", lambda *a, **k: [value])
    card = SimpleNamespace(feature=feature, open_slots=())
    (option,) = card_options(None, card)
    assert option.rule_label == "Sap: target has disadvantage"
    assert option.name == "Longsword"


@pytest.mark.django_db
@pytest.mark.story("U943")
def test_option_keys_match_allowed_values(club, character, cls):
    f = _feature(club, cls, name="Style", choice_kind="option", choice_count=1)
    for n in ("Zeta", "Alpha", "Mid"):
        FeatureOption.objects.create(feature=f, name=n, description="Does a thing. More.")
    options = card_options(character, _card(character, f))
    allowed = choices.allowed_values(character, f, slot=0)
    assert [o.key for o in options] == [a.key for a in allowed]
    assert {o.plain_line for o in options} == {"Does a thing."}


@pytest.mark.django_db
@pytest.mark.story("U2377")
def test_edited_srd_option_card(club, character, cls):
    from django.template.loader import render_to_string

    feature = _feature(club, cls, name="Style", choice_kind="option", choice_count=1)
    FeatureOption.objects.create(feature=feature, name="Defense", is_srd=True, srd_edited=True)
    (option,) = card_options(character, _card(character, feature))
    assert option.is_srd and option.srd_edited
    html = render_to_string("character_build/_pick_hand.html", {"hand_options": [(option, False)]})
    assert "SRD, edited" in html
