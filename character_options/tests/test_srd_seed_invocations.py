"""Eldritch Invocation picks follow the level table on the SRD Warlock."""

import pytest
from django.core.management import call_command

from accounts.club_seeding import seed_new_club
from character_build import build
from character_options import rules
from character_options.models import CharacterClass, OptionFeature
from character_options.srd_seed import PREVIOUS_SRD_CHOICE, seed_srd_features

NAME = "Eldritch Invocations"


@pytest.fixture
def invocations(club):
    report = seed_new_club(club)["srd_features"]
    assert not report.conflicts
    return OptionFeature.objects.filter(club=club, name=NAME, is_srd=True)


def _old(row, edition):
    count, description = PREVIOUS_SRD_CHOICE[(NAME.lower(), edition)]
    row.choice_count = count
    row.choice_count_kind = "fixed"
    row.description = description
    row.save()


@pytest.mark.story("U1104")
def test_new_club_rows_use_the_table(invocations):
    assert {f.edition for f in invocations} == {"2024", "2014"}
    for feature in invocations:
        assert (feature.choice_count_kind, feature.choice_count) == ("table", 0)
        assert not rules.feature_field_errors(vars(feature))
        assert "Record later picks" not in feature.description


@pytest.mark.story("U1104")
@pytest.mark.parametrize(
    ("edition", "level", "expected"),
    [
        ("2024", 1, 1),
        ("2024", 2, 3),
        ("2024", 5, 5),
        ("2024", 18, 10),
        ("2014", 1, 0),
        ("2014", 2, 2),
        ("2014", 5, 3),
    ],
)
def test_warlock_slots_by_level(invocations, character, edition, level, expected):
    character.class_option = CharacterClass.objects.get(club=character.club, name="Warlock")
    character.level = level
    character.rules_edition = edition
    character.save()
    slots = [s for s in build.choice_slots(character) if s.feature.name == NAME]
    assert len(slots) == expected


@pytest.mark.story("U1105")
def test_old_rows_are_filled_once(club, invocations):
    for row in invocations:
        _old(row, row.edition)
    report = seed_srd_features(club)
    assert not report.conflicts
    assert report.filled == 2
    for row in invocations:
        row.refresh_from_db()
        assert (row.choice_count_kind, row.choice_count) == ("table", 0)
        assert "Record later picks" not in row.description
    assert seed_srd_features(club).filled == 0


@pytest.mark.story("U1106")
def test_rows_a_club_changed_stay(club, invocations):
    rows = {row.edition: row for row in invocations}
    for row in rows.values():
        _old(row, row.edition)
    OptionFeature.objects.filter(pk=rows["2024"].pk).update(srd_edited=True)
    OptionFeature.objects.filter(pk=rows["2014"].pk).update(choice_count=4)
    seed_srd_features(club)
    for row in rows.values():
        row.refresh_from_db()
    assert rows["2024"].choice_count_kind == "fixed"
    assert rows["2014"].choice_count_kind == "fixed"
    assert rows["2014"].choice_count == 4


@pytest.mark.story("U1106")
def test_non_srd_row_stays(club, invocations):
    row = invocations.get(edition="2024")
    _old(row, "2024")
    OptionFeature.objects.filter(pk=row.pk).update(is_srd=False)
    seed_srd_features(club)
    row.refresh_from_db()
    assert row.choice_count_kind == "fixed"


@pytest.mark.story("U1106")
def test_changed_description_is_kept(club, invocations):
    row = invocations.get(edition="2024")
    _old(row, "2024")
    row.description = "Our own text."
    row.save()
    seed_srd_features(club)
    row.refresh_from_db()
    assert row.choice_count_kind == "table"
    assert row.description == "Our own text."


@pytest.mark.story("U1105")
def test_bad_level_table_is_a_conflict(club, invocations):
    row = invocations.get(edition="2024")
    _old(row, "2024")
    row.level_table["rows"][0]["values"][0] = "invalid"
    row.save()
    report = seed_srd_features(club)
    assert any(f"/ {NAME}:" in line for line in report.conflicts)
    row.refresh_from_db()
    assert row.choice_count_kind == "fixed"


@pytest.mark.story("U1105")
def test_command_records_the_catch_up(club, invocations):
    call_command("seed_srd_features", club=club.slug, apply=True)
    assert club.catch_ups.filter(key="srd_invocation_counts").exists()
