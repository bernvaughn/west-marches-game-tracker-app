"""A102: agents read a character's ability method, rolls and the club's ability rules."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from accounts.models import Membership, User
from agent_access.mcp import server  # noqa: F401
from agent_access.mcp.tools_character_build import build_block
from agent_access.tokens import create_token
from character_build import ability_scores
from character_build.models import ClubAbilityRules
from character_build.tests.ability_factories import KEYS, ability_rules, rolled

pytestmark = [pytest.mark.django_db, pytest.mark.story("A102")]


@pytest.fixture
def secret(club):
    user = User.objects.create_user("agent-a102@example.com", password="pw", display_name="GM")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return create_token(user, club, "Agent")[1]


def _abilities(call, secret, character):
    err, res = call(secret, "get_character", character_id=character.pk)
    assert not err
    return res["structuredContent"]["build"]["abilities"]


def _rules(call, secret):
    err, res = call(secret, "whoami")
    assert not err
    return res["structuredContent"]["ability_rules"]


def test_hand_base(call, secret, character):
    for i, key in enumerate(KEYS):
        setattr(character, key, 10 + i)
    character.save()
    a = _abilities(call, secret, character)
    assert a["method"] == ""
    assert a["method_label"] == "Entered by hand"
    assert a["base"] == {key: 10 + i for i, key in enumerate(KEYS)}
    assert a["latest_roll"] is None


def test_blank_character(call, secret, character):
    a = _abilities(call, secret, character)
    assert a["method_label"] == ""
    assert set(a["base"].values()) == {None}


def test_rolled_and_assigned(call, secret, character):
    roll = rolled(character)
    scores = dict(zip(KEYS, (15, 14, 12, 11, 10, 8), strict=True))
    ability_scores.assign(
        character, "roll", scores, by=Membership.objects.get(pk=character.owner_id), roll=roll
    )
    a = _abilities(call, secret, character)
    assert a["method"] == "roll"
    assert a["method_label"] == "Rolled"
    assert a["base"] == scores
    roll = a["latest_roll"]
    assert roll["totals"] == [15, 14, 12, 11, 10, 8]
    assert roll["formula"] == "4d6kh3"
    assert roll["formula_words"] == "4d6, drop the lowest"
    assert "T" in roll["at"]


def test_club_without_rules_row(call, secret, club):
    r = _rules(call, secret)
    assert r["roll_on"] and r["array_on"] and r["point_buy_on"] and r["free_on"]
    assert r["point_buy_budget"] == 27
    assert r["roll_formula"] == "4d6kh3"
    assert r["roll_formula_words"] == "4d6, drop the lowest"
    assert ClubAbilityRules.objects.count() == 0


def test_club_with_two_methods_off(call, secret, club):
    ability_rules(club, roll_on=False, point_buy_on=False, point_buy_budget=20, roll_formula="3d6")
    r = _rules(call, secret)
    assert (r["roll_on"], r["point_buy_on"]) == (False, False)
    assert (r["array_on"], r["free_on"]) == (True, True)
    assert r["point_buy_budget"] == 20
    assert r["roll_formula"] == "3d6"
    assert r["roll_formula_words"] == "3d6"


def test_one_extra_query(character):
    rolled(character)
    with CaptureQueriesContext(connection) as ctx:
        build_block(character)
    sql = [q["sql"] for q in ctx.captured_queries]
    assert sum("character_build_abilityroll" in q for q in sql) == 1
    assert not any("abilityscorechange" in q or "clubabilityrules" in q for q in sql)


def test_no_write_tool(mcp_raw, secret):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    names = [t["name"] for t in mcp_raw(secret, body).json()["result"]["tools"]]
    assert not [n for n in names if "roll" in n or "ability_score" in n or "assign_ability" in n]


def test_describe_names_fields(call, secret):
    err, res = call(secret, "describe_mcp", topic="character_build")
    assert not err
    text = str(res)
    assert "build.abilities" in text and "ability_rules" in text
