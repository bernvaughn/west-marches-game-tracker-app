"""Tests for the edition tag on option rows and the edition-aware SRD seed."""

from types import SimpleNamespace

import pytest
from django.db import IntegrityError, transaction

from accounts.models import Club
from character_options import srd_seed
from character_options.editions import backfill_editions, edition_q
from character_options.models import (
    Background,
    CharacterClass,
    Feat,
    OptionFeature,
    Species,
    Subclass,
)
from character_options.services import seed_default_options
from character_options.srd import SrdClass, SrdFeat, SrdFeature, SrdSubclass
from character_options.srd_seed import seed_srd_features

pytestmark = pytest.mark.django_db


@pytest.fixture
def club():
    return Club.objects.create(name="Edition Club")


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


@pytest.mark.story("U370")
def test_edition_q_matches_both_and_own():
    assert str(edition_q("2024")) == str(edition_q("2024", prefix=""))
    assert "feature__edition" in str(edition_q("2014", prefix="feature__"))


@pytest.mark.story("U370")
def test_edition_defaults_to_both(club, fighter):
    species = Species.objects.create(club=club, name="Elf")
    background = Background.objects.create(club=club, name="Sage")
    for obj in (fighter, species, background):
        assert obj.edition == ""


@pytest.mark.story("U370")
def test_subclass_same_name_other_edition_saves(club, fighter):
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", edition="2024")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", edition="2014")
    with pytest.raises(IntegrityError), transaction.atomic():
        Subclass.objects.create(club=club, character_class=fighter, name="champion", edition="2014")


@pytest.mark.story("U370")
def test_feat_same_name_other_edition_saves(club):
    Feat.objects.create(club=club, name="Grappler", edition="2024")
    Feat.objects.create(club=club, name="Grappler", edition="2014")
    with pytest.raises(IntegrityError), transaction.atomic():
        Feat.objects.create(club=club, name="GRAPPLER", edition="2024")


@pytest.mark.story("U370")
def test_feature_same_name_other_edition_saves(club, fighter):
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Second Wind", edition="2024"
    )
    OptionFeature.objects.create(
        club=club, character_class=fighter, name="Second Wind", edition="2014"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        OptionFeature.objects.create(
            club=club, character_class=fighter, name="second wind", edition="2014"
        )


@pytest.mark.story("U372")
def test_backfill_editions(club, fighter):
    sub = Subclass.objects.create(club=club, character_class=fighter, name="Champion", is_srd=True)
    own = Subclass.objects.create(club=club, character_class=fighter, name="Mine")
    feat = Feat.objects.create(club=club, name="Alert", is_srd=True)
    goliath = Species.objects.create(club=club, name="Goliath")
    elf = Species.objects.create(club=club, name="Elf")
    orc = Species.objects.create(club=club, name="ORC")
    aasimar = Species.objects.create(club=club, name="Aasimar")
    g_feat = OptionFeature.objects.create(club=club, species=goliath, name="Build", is_srd=True)
    e_feat = OptionFeature.objects.create(club=club, species=elf, name="Trance", is_srd=True)
    mine = OptionFeature.objects.create(club=club, species=elf, name="Custom")
    backfill_editions(Subclass, Feat, OptionFeature, Species)
    for obj in (sub, feat, e_feat, orc, aasimar):
        obj.refresh_from_db()
        assert obj.edition == "2024"
    for obj in (own, g_feat, mine, elf, goliath):
        obj.refresh_from_db()
        assert obj.edition == ""


def _fake(edition_attr=None, **kw):
    ns = SimpleNamespace(**kw)
    if edition_attr:
        ns.EDITION = edition_attr
    return ns


def _fighter(feature, subclass_name, subclass_feature):
    return SrdClass(
        "Fighter",
        features=(
            SrdFeature(feature, 1, "Heal."),
            SrdFeature("Martial Archetype", 3, "Pick.", choice_kind="subclass", choice_count=1),
        ),
        subclasses=(
            SrdSubclass(subclass_name, "Sub.", (SrdFeature(subclass_feature, 3, "Text."),)),
        ),
    )


@pytest.mark.story("U372")
def test_seed_tags_and_gates_editions(club, fighter, monkeypatch):
    fake24 = _fake(
        CLASSES=(_fighter("Second Wind", "Champion", "Improved Crit"),),
        FEATS=(SrdFeat("Alert", "general", "Text."),),
    )
    fake14 = _fake(
        "2014",
        CLASSES=(_fighter("Second Wind", "Champion", "Improved Crit"),),
        FEATS=(SrdFeat("Grappler", "general", "Text."),),
    )
    monkeypatch.setattr(srd_seed, "iter_srd_modules", lambda: [fake24, fake14])

    seed_srd_features(club, editions=("2024",))
    assert not OptionFeature.objects.filter(edition="2014").exists()
    assert not Feat.objects.filter(edition="2014").exists()
    assert OptionFeature.objects.filter(name="Second Wind", edition="2024").count() == 1
    assert Subclass.objects.filter(edition="2024").count() == 1

    report = seed_srd_features(club, editions=("2014", "2024"))
    assert report.added["features"] >= 3
    assert OptionFeature.objects.filter(name="Second Wind").count() == 2
    assert OptionFeature.objects.filter(
        edition="2014", choice_kind="subclass", character_class=fighter
    ).exists()
    assert Subclass.objects.filter(name="Champion").count() == 2
    assert Feat.objects.filter(name="Grappler", edition="2014").exists()
    assert not report.conflicts

    again = seed_srd_features(club, editions=("2014", "2024"))
    assert again.total_added == 0


@pytest.mark.story("U372")
def test_both_edition_item_is_not_duplicated(club, fighter, monkeypatch):
    fake = _fake(
        CLASSES=(SrdClass("Fighter", features=(SrdFeature("Shared", 1, "Text.", edition=""),)),),
    )
    monkeypatch.setattr(srd_seed, "iter_srd_modules", lambda: [fake])
    OptionFeature.objects.create(club=club, character_class=fighter, name="Shared", edition="2024")
    seed_srd_features(club)
    assert OptionFeature.objects.filter(name="Shared").count() == 1


@pytest.mark.story("U372")
def test_default_options_tag_orc_and_aasimar(club):
    seed_default_options(club)
    tagged = dict(Species.objects.for_club(club).values_list("name", "edition"))
    assert tagged["Orc"] == "2024"
    assert tagged["Aasimar"] == "2024"
    assert tagged["Elf"] == ""
