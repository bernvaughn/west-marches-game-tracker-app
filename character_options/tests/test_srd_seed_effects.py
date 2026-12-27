"""Tests for the SRD seeder's effects: create, fill, skip and the real data."""

import io
from types import SimpleNamespace

import pytest
from django.core.management import call_command

from accounts.models import Membership
from character_build import choices, numbers
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature
from character_options.services import seed_default_options
from character_options.srd import (
    SrdClass,
    SrdFeat,
    SrdFeature,
    SrdOption,
    max_hp_per_level,
    raise_score,
)
from character_options.srd_seed import seed_srd_features
from core.models import ClubCatchUp
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U633")]

HP = [{"target": "max_hp", "amount": "per_level", "value": 2}]


def _module(features=(), feats=(), edition="2024"):
    return SimpleNamespace(
        CLASSES=(SrdClass("Monk", features=tuple(features)),), FEATS=tuple(feats), EDITION=edition
    )


def _focus(**kw):
    return SrdFeature("Focus", 1, "SRD text", effects=(max_hp_per_level(1),), **kw)


@pytest.fixture
def monk(club):
    return CharacterClass.objects.create(club=club, name="Monk")


def _use(monkeypatch, *modules):
    monkeypatch.setattr("character_options.srd_seed.iter_srd_modules", lambda: modules)


def _row(monk, club, **kw):
    kw.setdefault("name", "Focus")
    kw.setdefault("edition", "2024")
    kw.setdefault("is_srd", True)
    kw.setdefault("level", 1)
    return OptionFeature.objects.create(club=club, character_class=monk, **kw)


def test_new_club_gets_effects_on_features_options_and_feats(club, monk, monkeypatch):
    style = SrdFeature(
        "Style",
        1,
        "x",
        choice_kind="option",
        choice_count=1,
        options=(SrdOption("Tank", "x", effects=(max_hp_per_level(3),)),),
    )
    feat = SrdFeat("Hardy", "general", "x", effects=(raise_score("strength", 1, 20),))
    _use(monkeypatch, _module([_focus(), style], [feat]))
    seed_srd_features(club)
    focus = OptionFeature.objects.get(club=club, name="Focus")
    assert focus.effects[0]["id"] == "e1"
    assert focus.effects[0]["value"] == 1
    assert FeatureOption.objects.get(feature__club=club, name="Tank").effects[0]["value"] == 3
    assert Feat.objects.get(club=club, name="Hardy").effects[0]["cap"] == 20


def test_fill_blank_srd_row(club, monk, monkeypatch):
    _use(monkeypatch, _module([_focus()]))
    row = _row(monk, club)
    report = seed_srd_features(club)
    row.refresh_from_db()
    assert row.effects[0]["amount"] == "per_level"
    assert report.filled_effects == 1
    assert report.filled == 0
    assert seed_srd_features(club).filled_effects == 0


def test_dry_run_writes_nothing(club, monk, monkeypatch):
    _use(monkeypatch, _module([_focus()]))
    row = _row(monk, club)
    report = seed_srd_features(club, apply=False)
    row.refresh_from_db()
    assert row.effects == []
    assert report.filled_effects == 1


def test_a_club_list_and_another_edition_stay(club, monk, monkeypatch):
    _use(monkeypatch, _module([_focus()]))
    own = _row(monk, club, effects=HP)
    other = _row(monk, club, edition="2014")
    report = seed_srd_features(club, editions=("2024",))
    own.refresh_from_db()
    other.refresh_from_db()
    assert own.effects == HP
    assert other.effects == []
    assert report.filled_effects == 0


def test_a_club_row_stays(club, monk, monkeypatch):
    _use(monkeypatch, _module([_focus()]))
    mine = _row(monk, club, is_srd=False)
    report = seed_srd_features(club)
    mine.refresh_from_db()
    assert mine.effects == []
    assert report.filled_effects == 0


def test_fill_option_under_an_srd_feature(club, monk, monkeypatch):
    style = SrdFeature(
        "Style",
        1,
        "x",
        choice_kind="option",
        choice_count=1,
        options=(SrdOption("Tank", "x", effects=(max_hp_per_level(3),)),),
    )
    _use(monkeypatch, _module([style]))
    row = _row(monk, club, name="Style", choice_kind="option", choice_count=1)
    option = FeatureOption.objects.create(feature=row, name="TANK", description="x")
    own = FeatureOption.objects.create(feature=row, name="Tank2", effects=HP)
    report = seed_srd_features(club)
    option.refresh_from_db()
    own.refresh_from_db()
    assert option.effects[0]["value"] == 3
    assert own.effects == HP
    assert report.filled_effects == 1


def test_fill_blank_srd_feat_but_not_a_club_feat(club, monkeypatch):
    feat = SrdFeat("Hardy", "general", "x", effects=(raise_score("strength", 1, 20),))
    _use(monkeypatch, _module(feats=[feat]))
    blank = Feat.objects.create(club=club, name="Hardy", is_srd=True, edition="2024")
    seed_srd_features(club)
    blank.refresh_from_db()
    assert blank.effects[0]["target"] == "ability"
    blank.is_srd = False
    blank.effects = []
    blank.save()
    assert seed_srd_features(club).filled_effects == 0


def test_bad_effect_is_a_conflict_and_writes_nothing(club, monk, monkeypatch):
    bad = SrdFeature("Focus", 1, "x", effects=({"target": "nope"},))
    _use(monkeypatch, _module([bad]))
    row = _row(monk, club)
    report = seed_srd_features(club)
    row.refresh_from_db()
    assert row.effects == []
    assert report.filled_effects == 0
    assert any("Unknown target" in c for c in report.conflicts)


def test_command_prints_count_and_records_catch_up(club, monk, monkeypatch):
    _use(monkeypatch, _module([_focus()]))
    _row(monk, club)
    out = io.StringIO()
    call_command("seed_srd_features", club=club.slug, apply=True, stdout=out)
    assert "Filled effects: 1" in out.getvalue()
    assert ClubCatchUp.objects.filter(club=club, key="srd_effects").exists()


def test_real_data_effects(club):
    seed_default_options(club)
    seed_srd_features(club)
    dwarf = OptionFeature.objects.get(
        club=club, species__name="Dwarf", name="Dwarven Toughness", edition="2024"
    )
    assert dwarf.effects[0]["target"] == "max_hp"
    champion = OptionFeature.objects.filter(club=club, name="Primal Champion")
    caps = {f.edition: f.effects[0]["cap"] for f in champion}
    assert caps == {"2024": 25, "2014": 24}
    asi = Feat.objects.get(club=club, name="Ability Score Improvement", edition="2024")
    assert asi.effects[0]["choose"] == {"count": 2, "from": [], "same_max": 2}
    scores = OptionFeature.objects.get(
        club=club, background__name="Sage", name="Ability Scores", edition="2024"
    )
    choose = scores.effects[0]["choose"]
    assert (choose["count"], choose["same_max"]) == (3, 2)
    assert choose["from"] == ["constitution", "intelligence", "wisdom"]
    defense = FeatureOption.objects.filter(feature__club=club, name="Defense")
    assert defense.exists() and all(o.effects[0]["target"] == "ac" for o in defense)


def test_2014_character_takes_the_2014_asi_feat(club, player):
    club.rules_edition = "2014"
    club.save()
    seed_default_options(club)
    seed_srd_features(club)
    fighter = CharacterClass.objects.for_club(club).get(name="Fighter")
    hero = Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=player, club=club),
        name="Hero",
        class_option=fighter,
        level=4,
    )
    feature = OptionFeature.objects.for_club(club).get(
        character_class=fighter, name="Ability Score Improvement", edition="2014"
    )
    allowed = [a.value for a in choices.allowed_values(hero, feature, slot=1)]
    asi = [f for f in allowed if f.name == "Ability Score Improvement"]
    assert [f.edition for f in asi] == ["2014"]
    parts = numbers.validate_parts(hero, asi[0], {"e1": ["strength", "strength"]})
    assert parts == {"e1": ["strength", "strength"]}
