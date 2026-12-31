"""The order and the counts of the level-up rows on the ready card."""

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.utils import timezone

from accounts.dashboard_ready import _levelup_rows, build_ready, todo_count
from accounts.models import Membership
from accounts.tests.test_dashboard_ready import _provider_request, _ready_result
from character_ac.tests.factories import give, make_armor, set_method
from character_build.build import load_build
from player_characters import levelup
from spells.tests.test_swap_service import gm, owner, setup  # noqa: F401

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def hero(club, setup):  # noqa: F811
    hero = setup[0]
    set_method(hero, "worked")
    give(hero, make_armor(club, "Chain Mail", 16, "none"))
    return hero


def _keys(result, name="display_rows"):
    return [row["key"] for row in result[name]]


def _html(club, result):
    return render_to_string(
        "accounts/_dashboard_ready.html",
        {"club": club, "provider_context": result},
        request=RequestFactory().get("/"),
    )


@pytest.mark.story("U1084")
@pytest.mark.story("U1085")
def test_level_up_rows_come_before_armour_and_the_town(club, player, hero):
    result = _ready_result(club, player, hero)
    keys = _keys(result)
    assert keys[: len(result["top_rows"])] == _keys(result, "top_rows")
    assert keys.index("spells") < keys.index("unworn_gear") < keys.index("town")
    assert keys.index("spell_swap") < keys.index("unworn_gear")
    html = _html(club, result)
    assert html.index("Choose spells") < html.index("Wear your Chain Mail") < html.index("Town")


@pytest.mark.story("U1084")
def test_set_up_row_comes_first(club, player, character):
    character.setup_open = True
    character.save()
    result = _ready_result(club, player, character)
    keys = _keys(result)
    assert keys[0] == "setup"
    assert keys.index("setup") < keys.index("town")


@pytest.mark.story("U1086")
def test_swap_is_optional_and_not_counted(club, player, hero):
    membership = Membership.objects.get(user=player, club=club)
    request = _provider_request(club, player)
    result = _ready_result(club, player, hero)
    swap = next(row for row in result["top_rows"] if row["key"] == "spell_swap")
    assert swap["optional"] is True
    assert "spell_swap" not in _keys(result, "rows")
    assert "Optional" in _html(club, result)
    ready = build_ready(request, club, hero, membership, timezone.now())
    assert ready["total"] == len(ready["rows"])
    assert todo_count(request, club, hero, membership) == len(
        [row for row in ready["rows"] if not row["done"]]
    )


@pytest.mark.story("U1086")
def test_a_card_with_only_the_swap_row_shows(club, player, hero):
    result = _ready_result(club, player, hero)
    only = {**result, "rows": [], "pointer_rows": [], "optional_rows": [], "session": None}
    only["display_rows"] = [row for row in result["top_rows"] if row["key"] == "spell_swap"]
    only["top_rows"] = only["display_rows"]
    assert " hidden" not in _html(club, only).split(">", 1)[0]


@pytest.mark.story("U1087")
@pytest.mark.story("U1088")
def test_each_row_links_to_its_step(club, hero):
    steps = {step.key: step for step in levelup.steps(hero) if not step.done}
    rows = _levelup_rows(hero, load_build(hero))
    assert [row["key"] for row in rows] == list(steps)
    for row in rows:
        assert row["url"] == steps[row["key"]].url


@pytest.mark.story("U1088")
def test_the_rows_stay_in_a_query_budget(hero, django_assert_max_num_queries):
    build = load_build(hero)
    with django_assert_max_num_queries(6):
        assert _levelup_rows(hero, build)
