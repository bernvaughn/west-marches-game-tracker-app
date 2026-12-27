"""SRD rows whose text states a permanent resistance, speed or skill rule carry the effect."""

import io
import re

import pytest
from django.core.management import call_command

from character_ac.tests.factories import give, make_armor, make_shield, mark, set_method
from character_build import build, numbers
from character_build.models import CharacterChoice
from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_build.tests.test_numbers import pick as pick_feat
from character_options.effects import normalize
from character_options.models import Feat, FeatureOption, OptionFeature, Species
from character_options.services import seed_default_options
from character_options.srd import iter_srd_modules
from character_options.srd_seed import seed_srd_features
from core import catch_up
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1664")]

DAMAGE_TYPES = (
    "acid|bludgeoning|cold|fire|force|lightning|necrotic|piercing|poison|psychic|"
    "radiant|slashing|thunder"
)
RESISTANCE_TEXT = re.compile(rf"resistance to ({DAMAGE_TYPES}) damage", re.IGNORECASE)
ANCESTRY_DAMAGE = re.compile(rf"^({DAMAGE_TYPES}) damage\.", re.IGNORECASE)
SPEED_TEXT = re.compile(r"speed (?:increases|rises) by \d+ feet", re.IGNORECASE)

# (edition, name) of rows whose text states a temporary or situational rule.
# Add a row only with a reason comment.
EXEMPT = set()


def _rows(module):
    """Yield (edition, name, description, effects) for every SRD row in a module."""
    edition = getattr(module, "EDITION", "2024")

    def row(item, parent_edition):
        ed = getattr(item, "edition", None) or parent_edition
        yield ed, item.name, item.description, item.effects
        for option in getattr(item, "options", ()):
            yield from row(option, ed)

    for name in ("CLASSES", "SPECIES", "BACKGROUNDS"):
        for parent in getattr(module, name, ()):
            parent_ed = getattr(parent, "edition", None) or edition
            for feature in parent.features:
                yield from row(feature, parent_ed)
            for sub in getattr(parent, "subclasses", ()):
                sub_ed = sub.edition or parent_ed
                for feature in sub.features:
                    yield from row(feature, sub_ed)
    for feat in getattr(module, "FEATS", ()):
        yield from row(feat, edition)


def test_a_permanent_resistance_or_speed_rule_has_an_effect():
    missing = []
    for module in iter_srd_modules():
        for edition, name, text, effects in _rows(module):
            if (edition, name) in EXEMPT:
                continue
            damages = RESISTANCE_TEXT.findall(text)
            damages.extend(ANCESTRY_DAMAGE.findall(text))
            for damage in damages:
                if not any(
                    e.get("target") == "resistance" and e.get("key") == damage.lower()
                    for e in effects
                ):
                    missing.append((edition, name, f"resistance {damage}"))
            if SPEED_TEXT.search(text) and not any(e.get("target") == "speed" for e in effects):
                missing.append((edition, name, "speed"))
    assert missing == []


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


def _resistances(effects):
    return {e["key"] for e in effects if e["target"] == "resistance"}


def test_species_resistances_are_seeded(seeded):
    club = seeded
    hellish = OptionFeature.objects.get(club=club, name="Hellish Resistance", edition="2014")
    assert _resistances(hellish.effects) == {"fire"}
    for edition in ("2014", "2024"):
        dwarf = OptionFeature.objects.get(
            club=club, species__name="Dwarf", name="Dwarven Resilience", edition=edition
        )
        assert _resistances(dwarf.effects) == {"poison"}
    legacy = {
        o.name: _resistances(o.effects)
        for o in FeatureOption.objects.filter(feature__club=club, name__in=_LEGACIES)
    }
    assert legacy == {"Abyssal": {"poison"}, "Chthonic": {"necrotic"}, "Infernal": {"fire"}}


_LEGACIES = ("Abyssal", "Chthonic", "Infernal")


def _seeded_feature(club, name, edition):
    return OptionFeature.objects.get(club=club, name=name, edition=edition)


def _srd(name, edition):
    """Return the SRD class feature or feat with this name and edition."""
    for module in iter_srd_modules():
        for ed, row_name, _text, _effects in _rows(module):
            if (ed, row_name) == (edition, name):
                return _find(module, name, edition)
    raise LookupError(name)


def _find(module, name, edition):
    default = getattr(module, "EDITION", "2024")
    for cls in getattr(module, "CLASSES", ()):
        for feature in cls.features:
            if feature.name == name and (feature.edition or cls.edition or default) == edition:
                return feature
    for feat in getattr(module, "FEATS", ()):
        if feat.name == name and (feat.edition or default) == edition:
            return feat
    raise LookupError(name)


def _wear(club, hero, item, role):  # noqa: F811
    give(hero, item)
    mark(hero, item, role)


def _worked(club, hero):  # noqa: F811
    hero.species_option = Species.objects.create(club=club, name="Human", speed=30)
    hero.save()
    set_method(hero, "worked")


def _speed(hero):  # noqa: F811
    return numbers.sheet_numbers(hero)[("speed", "")].total


@pytest.mark.parametrize("edition", ["2014", "2024"])
def test_barbarian_fast_movement_needs_no_heavy_armor(club, hero, edition):  # noqa: F811
    row = _srd("Fast Movement", edition)
    _worked(club, hero)
    grant(club, hero, list(row.effects), name="Fast Movement")
    hero.level = 5
    hero.save()
    assert _speed(hero) == 40
    _wear(club, hero, make_armor(club, "Plate", 18, "none"), "armor")
    assert _speed(hero) == 30


@pytest.mark.parametrize("edition", ["2014", "2024"])
@pytest.mark.parametrize(("level", "feet"), [(2, 10), (6, 15)])
def test_monk_unarmored_movement_follows_level(club, hero, edition, level, feet):  # noqa: F811
    row = _srd("Unarmored Movement", edition)
    _worked(club, hero)
    grant(club, hero, list(row.effects), name="Unarmored Movement", level_table=row.level_table)
    hero.level = level
    hero.save()
    assert _speed(hero) == 30 + feet
    shield = make_shield(club)
    _wear(club, hero, shield, "shield")
    assert _speed(hero) == 30


def test_monk_unarmored_movement_is_lost_in_armor(club, hero):  # noqa: F811
    row = _srd("Unarmored Movement", "2024")
    _worked(club, hero)
    grant(club, hero, list(row.effects), name="Unarmored Movement", level_table=row.level_table)
    _wear(club, hero, make_armor(club, "Leather", 11, "full"), "armor")
    assert _speed(hero) == 30


def test_ranger_roving_needs_no_heavy_armor(seeded):
    roving = OptionFeature.objects.get(club=seeded, name="Roving", edition="2024")
    assert roving.effects[0]["condition"] == "no_heavy_armor"
    assert roving.effects[0]["value"] == 10


def test_skilled_marks_three_picked_skills(club, hero):  # noqa: F811
    srd = _srd("Skilled", "2024")
    skilled = Feat.objects.create(
        club=club, name="Skilled", category="origin", effects=normalize(list(srd.effects))
    )
    effect_id = skilled.effects[0]["id"]
    picks = ["athletics", "history", "stealth"]
    row = pick_feat(hero, skilled)
    CharacterChoice.objects.filter(pk=row.pk).update(parts={effect_id: picks})
    got = build.proficiencies(hero).skills
    assert {key for key, value in got.items() if value.level == "proficient"} >= set(picks)


def test_catch_up_fills_blank_effects_and_reports_edited_rows(seeded):
    club = seeded
    fast = _seeded_feature(club, "Fast Movement", "2024")
    unarmored = _seeded_feature(club, "Unarmored Movement", "2024")
    OptionFeature.objects.filter(pk=fast.pk).update(effects=[])
    OptionFeature.objects.filter(pk=unarmored.pk).update(effects=[], srd_edited=True)
    ClubCatchUp.objects.filter(club=club, key="srd_permanent_rules").delete()
    out = io.StringIO()
    call_command("seed_srd_features", club=club.slug, apply=True, stdout=out)
    fast.refresh_from_db()
    unarmored.refresh_from_db()
    assert fast.effects and fast.effects[0]["condition"] == "no_heavy_armor"
    assert unarmored.effects == []
    assert "kept edited feature Unarmored Movement" in out.getvalue()


def test_the_catch_up_entry_is_listed():
    entry = catch_up.entry_for_key("srd_permanent_rules")
    assert entry is not None and entry.command == "seed_srd_features"
