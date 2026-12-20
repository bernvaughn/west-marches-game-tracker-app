"""Pick a tool (or a skill or tool) from a feature."""

import pytest
from bs4 import BeautifulSoup
from django.core.exceptions import ValidationError
from django.urls import reverse

from character_build import build, choices
from character_options import rules
from character_options.models import CharacterClass, OptionFeature, Species

pytestmark = [pytest.mark.django_db, pytest.mark.story("U839")]


@pytest.fixture
def hero(character, club):
    character.species_option = Species.objects.create(club=club, name="Warforged")
    character.class_option = CharacterClass.objects.create(club=club, name="Fighter")
    character.level = 3
    character.save()
    return character


def feature(hero, kind, name="Specialized Design", **fields):
    return OptionFeature.objects.create(
        club=hero.club,
        species=hero.species_option,
        name=name,
        choice_kind=kind,
        choice_count=fields.pop("choice_count", 1),
        **fields,
    )


def keys(hero, feat, slot=0):
    return [a.key for a in choices.allowed_values(hero, feat, slot=slot)]


def test_picked_tool_shows_on_the_sheet_with_its_source(hero, login, player):
    design = feature(hero, "tool", choice_from=["thieves_tools", "smiths_tools"])
    choices.record_pick(hero, design, 0, "thieves_tools", "", None)
    assert build.proficiencies(hero).tools == {"thieves_tools": ("Specialized Design",)}
    response = login(player).get(reverse("characters:detail", args=[hero.club.slug, hero.pk]))
    soup = BeautifulSoup(response.content, "html.parser")
    rows = [
        [s.get_text(strip=True) for s in row.find_all("span")]
        for row in soup.select(".wm-build-tool-list li")
    ]
    assert rows == [["Thieves' Tools", "Proficient", "Specialized Design"]]


def test_choice_from_limits_tools_and_empty_means_any(hero):
    limited = feature(hero, "tool", choice_from=["thieves_tools", "smiths_tools"])
    assert set(keys(hero, limited)) == {
        "smiths_tools",
        "thieves_tools",
    }
    anything = feature(hero, "tool", name="Any tool")
    assert set(keys(hero, anything)) == set(rules.TOOL_KEYS)
    OptionFeature.objects.create(
        club=hero.club, species=hero.species_option, name="Kit", grants_tools=["thieves_tools"]
    )
    assert "thieves_tools" not in keys(hero, anything)
    with pytest.raises(ValidationError, match="Thieves' Tools is already a proficiency"):
        choices.record_pick(hero, anything, 0, "thieves_tools", "", None)
    with pytest.raises(ValidationError):
        choices.record_pick(hero, anything, 0, "stealth", "", None)


def test_skill_tool_offers_skills_and_tools(hero):
    both = feature(hero, "skill_tool", choice_from=["stealth", "thieves_tools"], choice_count=2)
    assert keys(hero, both) == ["stealth", "thieves_tools"]
    anything = feature(hero, "skill_tool", name="Versatility")
    offered = keys(hero, anything)
    assert "stealth" in offered and "thieves_tools" in offered
    choices.record_pick(hero, both, 0, "stealth", "", None)
    choices.record_pick(hero, both, 1, "thieves_tools", "", None)
    profs = build.proficiencies(hero)
    assert profs.skills["stealth"].sources == ("Specialized Design",)
    assert profs.tools == {"thieves_tools": ("Specialized Design",)}
    assert keys(hero, anything).count("stealth") == 0
    assert "thieves_tools" not in keys(hero, anything)


def test_old_skill_and_expertise_picks_still_work(hero):
    skill = feature(hero, "skill", name="Skill", choice_from=["stealth"])
    expert = feature(hero, "expertise", name="Expert", choice_from=["stealth"])
    choices.record_pick(hero, skill, 0, "stealth", "", None)
    choices.record_pick(hero, expert, 0, "stealth", "", None)
    profs = build.proficiencies(hero)
    assert profs.skills["stealth"].level == "expertise"
    assert profs.skills["stealth"].sources == ("Expert", "Skill")
    assert profs.tools == {}


def test_expertise_sees_a_skill_from_a_skill_tool_pick(hero):
    both = feature(hero, "skill_tool", choice_from=["stealth"])
    expert = feature(hero, "expertise", name="Expert")
    assert keys(hero, expert) == []
    choices.record_pick(hero, both, 0, "stealth", "", None)
    assert keys(hero, expert) == ["stealth"]


def test_picker_page_uses_a_select_and_saves_the_pick(hero, login, player, club):
    both = feature(hero, "skill_tool", choice_from=["stealth", "thieves_tools"])
    client = login(player)
    url = reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": hero.pk})
    soup = BeautifulSoup(client.get(url).content, "html.parser")
    select = soup.select_one(f'select[name="pick-{both.pk}-0-value"]')
    assert [g["label"] for g in select.find_all("optgroup")] == ["Skills", "Tools"]
    assert "Choose a skill or tool" in select.get_text()
    client.post(url, {f"pick-{both.pk}-0-value": "thieves_tools", f"pick-{both.pk}-0-note": ""})
    assert build.proficiencies(hero).tools == {"thieves_tools": ("Specialized Design",)}
