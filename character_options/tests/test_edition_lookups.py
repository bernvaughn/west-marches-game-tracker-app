"""Tests for edition-aware name lookups."""

import pytest

from character_options import rules
from character_options.editions import BOTH, EDITION_2014, EDITION_2024, club_edition
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass
from character_options.services import match_option

pytestmark = [pytest.mark.django_db, pytest.mark.story("U370")]


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter")


def _feature(club, source, edition, name="Second Wind", **extra):
    return OptionFeature.objects.create(
        club=club, name=name, character_class=source, edition=edition, **extra
    )


@pytest.mark.parametrize(
    ("existing", "new", "clash"),
    [
        (EDITION_2014, EDITION_2014, True),
        (EDITION_2014, EDITION_2024, False),
        (EDITION_2024, EDITION_2014, False),
        (BOTH, EDITION_2014, True),
        (BOTH, EDITION_2024, True),
        (EDITION_2024, BOTH, True),
        (EDITION_2014, BOTH, True),
    ],
)
def test_name_clash_by_edition(club, fighter, existing, new, clash):
    _feature(club, fighter, existing)
    errors = rules.validate_feature(
        club, fighter, {"name": "second wind", "edition": new, "level": 1}
    )
    assert ("name" in errors) is clash


def test_edition_falls_back_to_instance(club, fighter):
    old = _feature(club, fighter, EDITION_2014)
    new = _feature(club, fighter, EDITION_2024)
    assert "name" not in rules.validate_feature(
        club, fighter, {"name": "Second Wind", "level": 1}, instance=new
    )
    assert "name" not in rules.validate_feature(
        club, fighter, {"name": "Second Wind", "level": 1}, instance=old
    )


def test_one_active_subclass_choice_per_edition(club, fighter):
    _feature(club, fighter, EDITION_2014, name="A", choice_kind="subclass")
    fields = {"name": "B", "choice_kind": "subclass", "level": 3}
    assert "choice_kind" not in rules.validate_feature(
        club, fighter, {**fields, "edition": EDITION_2024}
    )
    assert "choice_kind" in rules.validate_feature(
        club, fighter, {**fields, "edition": EDITION_2014}
    )
    _feature(club, fighter, EDITION_2024, name="B", choice_kind="subclass")
    assert "choice_kind" in rules.validate_feature(
        club, fighter, {**fields, "name": "C", "edition": EDITION_2024}
    )


def test_both_subclass_choice_clashes_with_all(club, fighter):
    _feature(club, fighter, BOTH, name="A", choice_kind="subclass")
    fields = {"name": "B", "choice_kind": "subclass", "level": 3}
    for edition in (EDITION_2014, EDITION_2024, BOTH):
        errors = rules.validate_feature(club, fighter, {**fields, "edition": edition})
        assert "choice_kind" in errors


def test_match_option_prefers_club_edition(club):
    a = Feat.objects.create(club=club, name="Grappler", edition=EDITION_2014)
    b = Feat.objects.create(club=club, name="grappler", edition=EDITION_2024)
    c = Feat.objects.create(club=club, name="GRAPPLER", edition=BOTH)
    assert match_option(club, Feat, "Grappler") == b
    b.delete()
    assert match_option(club, Feat, "Grappler") == c
    c.delete()
    assert match_option(club, Feat, "Grappler") == a


def test_match_option_follows_club_edition(club):
    a = Feat.objects.create(club=club, name="Grappler", edition=EDITION_2014)
    Feat.objects.create(club=club, name="grappler", edition=EDITION_2024)
    club.rules_edition = EDITION_2014
    assert match_option(club, Feat, "Grappler") == a


def test_club_edition_default(club):
    assert club_edition(club) == EDITION_2024
    club.rules_edition = EDITION_2014
    assert club_edition(club) == EDITION_2014


def test_subclass_same_name_two_editions(club, fighter):
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", edition="2014")
    Subclass.objects.create(club=club, character_class=fighter, name="Champion", edition="2024")
    assert Subclass.objects.filter(name="Champion").count() == 2
