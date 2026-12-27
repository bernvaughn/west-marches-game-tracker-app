import io

import pytest
from django.core.management import call_command

from character_build import build, numbers, panel_skills
from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_options.models import OptionFeature
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from character_options.tests.test_srd_permanent_rules import _srd
from core import catch_up
from core.models import ClubCatchUp

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1765")]

NAME = "Jack of All Trades"


@pytest.mark.parametrize("edition, initiative", [("2014", 3), ("2024", 2)])
def test_level_six_bard(club, hero, edition, initiative):  # noqa: F811
    hero.fighter.name = "Bard"
    hero.fighter.save()
    hero.intelligence = hero.charisma = hero.constitution = 10
    hero.level = 6
    hero.rules_edition = edition
    hero.save()
    feature = _srd(NAME, edition)
    grant(club, hero, list(feature.effects), name=NAME)
    grant(
        club,
        hero,
        [
            {"target": "skill", "key": "athletics", "amount": "proficient"},
            {"target": "skill", "key": "stealth", "amount": "expertise"},
        ],
        name="Training",
    )
    sheet = numbers.sheet_numbers(hero)
    assert sheet["initiative", ""].total == initiative
    context = panel_skills.context(None, hero)
    assert [row["value"] for row in context["passive_rows"]] == ["14", "14", "11"]
    assert {row.key: row.modifier for row in context["skill_rows"]} == {
        key: number.total for (target, key), number in sheet.items() if target == "skill"
    }
    assert sheet["skill", "athletics"].total == 7
    assert sheet["skill", "stealth"].total == 8
    skills = [n for n in sheet.values() if n.target == "skill"]
    assert len(skills) == 18
    for skill in skills:
        lines = [line for line in skill.effects if line.label == NAME]
        if skill.key in ("athletics", "stealth"):
            assert lines == []
        else:
            assert len(lines) == 1 and lines[0].counted and lines[0].amount == 1
            assert skill.total == skill.base.amount + 1
    assert set(build.proficiencies(hero).skills) == {"athletics", "stealth"}


def test_two_sources_count_once(club, hero):  # noqa: F811
    hero.level = 9
    hero.save()
    for name in (NAME, "Second source"):
        grant(club, hero, list(_srd(NAME, "2024").effects), name=name)
    assert numbers.sheet_number(hero, "skill", "perception").total == 5


def test_seed_and_catch_up_keep_edits(club):
    seed_default_options(club)
    seed_srd_features(club)
    rows = OptionFeature.objects.filter(club=club, name=NAME)
    assert set(rows.values_list("edition", flat=True)) == {"2014", "2024"}
    assert all(row.effects[0]["amount"] == "half_proficiency" for row in rows)
    entry = catch_up.entry_for_key("srd_jack_of_all_trades")
    rows.update(effects=[])
    rows.filter(edition="2014").update(srd_edited=True)
    ClubCatchUp.objects.filter(club=club, key=entry.key).delete()
    call_command(entry.command, club=club.slug, apply=True, stdout=io.StringIO())
    assert rows.get(edition="2024").effects[0]["amount"] == "half_proficiency"
    assert rows.get(edition="2014").effects == []
    assert ClubCatchUp.objects.filter(club=club, key=entry.key).exists()
