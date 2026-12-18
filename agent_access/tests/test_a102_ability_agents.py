"""A102: agents read a character's ability method, rolls and club rules."""

import pytest
from asgiref.sync import async_to_sync
from django.db import connection
from django.test.utils import CaptureQueriesContext

from agent_access.mcp.server import server
from agent_access.mcp.tools_character_build import build_block
from agent_access.mcp.tools_describe import describe_all
from character_build import ability_scores
from character_build.tests.ability_factories import KEYS, owner_of, rolled

pytestmark = [pytest.mark.django_db, pytest.mark.story("A102")]


def _data(mcp, secret, tool, **args):
    status, result = mcp(secret, tool, **args)
    assert status == 200 and not result.get("isError"), result
    return result["structuredContent"]


class _Ctx:
    def __init__(self, club):
        self.club = club


def test_hand_base_abilities(mcp, gm_connection, character):
    """Blank method with six scores set -> method "", label "Entered by hand"."""
    secret = gm_connection[1]
    for key in KEYS:
        setattr(character, key, 10)
    character.save()

    data = _data(mcp, secret, "get_character", character_id=character.pk)
    abilities = data["build"]["abilities"]
    assert abilities["method"] == ""
    assert abilities["method_label"] == "Entered by hand"
    assert abilities["base"] == {k: 10 for k in KEYS}
    assert abilities["latest_roll"] is None


def test_blank_character_abilities(mcp, gm_connection, character):
    """No scores -> method_label "" and base all None."""
    secret = gm_connection[1]
    data = _data(mcp, secret, "get_character", character_id=character.pk)
    abilities = data["build"]["abilities"]
    assert abilities["method"] == ""
    assert abilities["method_label"] == ""
    assert abilities["base"] == {k: None for k in KEYS}
    assert abilities["latest_roll"] is None


def test_rolled_and_assigned_abilities(mcp, gm_connection, character):
    """Rolled then assigned -> method "roll", label "Rolled", latest roll present."""
    secret = gm_connection[1]
    roll = rolled(character)
    ability_scores.assign(
        character,
        "roll",
        dict(zip(KEYS, (15, 14, 12, 11, 10, 8), strict=True)),
        by=owner_of(character),
        roll=roll,
    )

    data = _data(mcp, secret, "get_character", character_id=character.pk)
    abilities = data["build"]["abilities"]
    assert abilities["method"] == "roll"
    assert abilities["method_label"] == "Rolled"
    latest = abilities["latest_roll"]
    assert latest["totals"] == [15, 14, 12, 11, 10, 8]
    assert latest["formula_words"] == "4d6, drop the lowest"
    assert latest["at"] == roll.at.isoformat()


def test_whoami_ability_rules_defaults_when_no_row(mcp, gm_connection, club):
    """Club with no rules row -> defaults, and nothing is written."""
    from character_build.models import ClubAbilityRules

    assert ClubAbilityRules.objects.count() == 0
    secret = gm_connection[1]
    data = _data(mcp, secret, "whoami")
    rules = data["ability_rules"]
    assert rules == {
        "roll_on": True,
        "array_on": True,
        "point_buy_on": True,
        "free_on": True,
        "point_buy_budget": 27,
        "roll_formula": "4d6kh3",
        "roll_formula_words": "4d6, drop the lowest",
    }
    assert ClubAbilityRules.objects.count() == 0


def test_whoami_ability_rules_with_methods_off(mcp, gm_connection, club):
    """Club with two methods off -> those values, words for 3d6."""
    from character_build import ability_scores

    ability_scores.rules_for(club)  # ensure defaults exist in memory only
    from character_build.models import ClubAbilityRules

    ClubAbilityRules.objects.update_or_create(
        club=club,
        defaults={
            "roll_on": False,
            "point_buy_on": False,
            "point_buy_budget": 20,
            "roll_formula": "3d6",
        },
    )
    secret = gm_connection[1]
    data = _data(mcp, secret, "whoami")
    rules = data["ability_rules"]
    assert rules["roll_on"] is False
    assert rules["array_on"] is True
    assert rules["point_buy_on"] is False
    assert rules["free_on"] is True
    assert rules["point_buy_budget"] == 20
    assert rules["roll_formula"] == "3d6"
    assert rules["roll_formula_words"] == "3d6"


def test_get_character_query_bound(gm_connection, character):
    """build_block runs one query naming character_build_abilityroll,
    and none naming abilityscorechange or clubabilityrules."""
    with CaptureQueriesContext(connection) as ctx:
        build_block(character)
    sql = " ".join(q["sql"] for q in ctx.captured_queries)
    assert sql.count("character_build_abilityroll") >= 1
    assert "abilityscorechange" not in sql
    assert "clubabilityrules" not in sql


def test_no_write_tool_and_describe_names_fields(mcp, gm_connection, club):
    """No registered tool rolls or assigns ability scores, and describe names both."""
    tools = async_to_sync(server.list_tools)()
    names = [t.name for t in tools]
    for name in names:
        assert "roll" not in name, name
        assert "assign_ability" not in name, name
        assert "ability_score" not in name, name

    rule = describe_all(_Ctx(club))["character_build_rule"]
    assert "build.abilities" in rule
    assert "ability_rules" in rule
