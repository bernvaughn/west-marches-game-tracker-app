"""Plain lines and rule labels on SRD feats and options."""

import pytest

from accounts.club_seeding import seed_new_club
from character_options.models import Feat, FeatureOption, OptionFeature
from character_options.srd import iter_srd_modules
from character_options.srd_seed import seed_srd_features

DEFENSE_LINE = "You are harder to hit while you wear armor."
DEFENSE_LABEL = "+1 Armor Class"
FEATS = (
    "Archery",
    "Defense",
    "Great Weapon Fighting",
    "Two-Weapon Fighting",
    "Alert",
    "Magic Initiate",
    "Savage Attacker",
    "Skilled",
)


def _srd_items():
    for module in iter_srd_modules():
        yield from getattr(module, "FEATS", ())
        for cls in getattr(module, "CLASSES", ()):
            for feature in cls.features:
                yield feature
                yield from feature.options
            for sub in cls.subclasses:
                yield sub
                for feature in sub.features:
                    yield feature
                    yield from feature.options


def _style_options():
    return FeatureOption.objects.filter(
        feature__name__in=("Fighting Style", "Additional Fighting Style"), feature__is_srd=True
    )


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    return club


@pytest.mark.story("U943")
def test_srd_text_is_within_limits():
    for item in _srd_items():
        line = item.plain_line
        assert len(line) <= 160 and len(line.split()) <= 20, item.name
        label = getattr(item, "rule_label", "")
        assert len(label) <= 40 and len(label.split()) <= 5, item.name


@pytest.mark.story("U943")
def test_new_club_gets_text(seeded):
    for name in FEATS:
        feat = Feat.objects.get(club=seeded, name=name, edition="2024")
        assert feat.plain_line
        assert feat.rule_label
        assert not feat.srd_edited
    defense = Feat.objects.get(club=seeded, name="Defense", edition="2024")
    assert (defense.plain_line, defense.rule_label) == (DEFENSE_LINE, DEFENSE_LABEL)
    options = _style_options().filter(feature__edition="2014", feature__is_srd=True)
    assert options.exists()
    assert not options.filter(plain_line="").exists()
    assert not options.filter(rule_label="").exists()
    for option in options.filter(name="Defense"):
        assert (option.plain_line, option.rule_label) == (DEFENSE_LINE, DEFENSE_LABEL)
    classes = set(options.values_list("feature__character_class__name", flat=True))
    assert {"Fighter", "Paladin", "Ranger"} <= classes


@pytest.mark.story("U943")
def test_seeder_fills_blank_fields_on_existing_rows(seeded):
    Feat.objects.filter(club=seeded).update(plain_line="", rule_label="")
    FeatureOption.objects.filter(feature__club=seeded).update(plain_line="", rule_label="")
    report = seed_srd_features(seeded)
    assert report.filled_help > 0
    assert Feat.objects.get(club=seeded, name="Defense", edition="2024").plain_line == DEFENSE_LINE
    assert not _style_options().filter(feature__club=seeded, plain_line="").exists()
    assert not Feat.objects.filter(club=seeded).filter(srd_edited=True).exists()
    assert not OptionFeature.objects.filter(club=seeded, srd_edited=True).exists()
    assert not _style_options().filter(feature__club=seeded, feature__srd_edited=True).exists()


@pytest.mark.story("U943")
def test_club_text_is_kept(seeded):
    Feat.objects.filter(club=seeded, name="Defense").update(plain_line="Our line.")
    option = _style_options().filter(feature__club=seeded, name="Defense").first()
    FeatureOption.objects.filter(pk=option.pk).update(plain_line="Our option line.", rule_label="")
    seed_srd_features(seeded)
    assert Feat.objects.get(club=seeded, name="Defense", edition="2024").plain_line == "Our line."
    option.refresh_from_db()
    assert option.plain_line == "Our option line."
    assert option.rule_label == DEFENSE_LABEL


@pytest.mark.story("U943")
def test_edited_and_non_srd_rows_get_no_fill(seeded):
    Feat.objects.filter(club=seeded, name="Defense").update(plain_line="", srd_edited=True)
    Feat.objects.filter(club=seeded, name="Archery").update(plain_line="", is_srd=False)
    seed_srd_features(seeded)
    assert not Feat.objects.get(club=seeded, name="Defense", edition="2024").plain_line
    assert not Feat.objects.get(club=seeded, name="Archery", edition="2024").plain_line
    fighter = OptionFeature.objects.filter(
        club=seeded, name="Fighting Style", character_class__name="Fighter", edition="2014"
    )
    FeatureOption.objects.filter(feature__in=fighter).update(plain_line="")
    fighter.update(srd_edited=True)
    seed_srd_features(seeded)
    assert not FeatureOption.objects.filter(feature__in=fighter).exclude(plain_line="").exists()
    fighter.update(srd_edited=False, is_srd=False)
    seed_srd_features(seeded)
    assert not FeatureOption.objects.filter(feature__in=fighter).exclude(plain_line="").exists()
