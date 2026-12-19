"""The seeded subclass text no longer names the SRD subclass."""

import importlib

import pytest

from character_options import srd_seed
from character_options.models import CharacterClass, OptionFeature

_m = importlib.import_module("character_options.migrations.0007_remove_srd_subclass_sentence")
SUBCLASS_SENTENCE_FIXES = _m.SUBCLASS_SENTENCE_FIXES
remove_srd_subclass_sentence = _m.remove_srd_subclass_sentence
restore_srd_subclass_sentence = _m.restore_srd_subclass_sentence


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def _row(club, fighter, text, name="Archetype"):
    return OptionFeature.objects.create(
        club=club, character_class=fighter, name=name, choice_kind="subclass", description=text
    )


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_exact_seeded_text_is_rewritten_and_restored(club, fighter):
    old, new = next(iter(SUBCLASS_SENTENCE_FIXES.items()))
    row = _row(club, fighter, old)
    remove_srd_subclass_sentence(OptionFeature)
    row.refresh_from_db()
    assert row.description == new
    restore_srd_subclass_sentence(OptionFeature)
    row.refresh_from_db()
    assert row.description == old


@pytest.mark.django_db
@pytest.mark.story("U455")
def test_changed_description_is_kept(club, fighter):
    old = next(iter(SUBCLASS_SENTENCE_FIXES))
    row = _row(club, fighter, old + " Our club adds more.")
    remove_srd_subclass_sentence(OptionFeature)
    row.refresh_from_db()
    assert row.description == old + " Our club adds more."


@pytest.mark.story("U455")
def test_seed_data_has_no_srd_has_sentence():
    texts = [
        f.description
        for mod in srd_seed.iter_srd_modules()
        for cls in getattr(mod, "CLASSES", ())
        for f in cls.features
        if f.choice_kind == "subclass"
    ]
    assert texts
    assert not any("The SRD has" in t for t in texts)
