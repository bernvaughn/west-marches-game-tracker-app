"""Base shapes, the worn hook, entries and targets with no base."""

import pytest

from character_build import build, numbers
from character_build.tests.test_numbers import grant, hero  # noqa: F401
from core import request_memo

pytestmark = [pytest.mark.django_db, pytest.mark.story("U719")]


@pytest.fixture(autouse=True)
def restore():
    bases, loader = dict(numbers._BASES), numbers._WORN[0]
    yield
    numbers._BASES.clear()
    numbers._BASES.update(bases)
    numbers._WORN[0] = loader


class FakeWorn:
    def __init__(self, armor=False, shield=False):
        self.armor, self.shield = armor, shield


def defense(club, hero):  # noqa: F811
    return grant(
        club, hero, [{"target": "ac", "amount": "fixed", "value": 1, "condition": "armor"}]
    )


def test_pair_and_base_give_the_same_number(club, hero):  # noqa: F811
    before = numbers.sheet_number(hero, "ac")
    numbers.register_base(
        "ac", lambda ctx, key: numbers.Base(value=ctx.character.armor_class, label="x"), kind="hand"
    )
    after = numbers.sheet_number(hero, "ac")
    assert before.total == after.total == 15


def test_base_kind_detail_and_lines(club, hero):  # noqa: F811
    line = numbers.Line("Armor", 2, "AC 12", True)
    numbers.register_base(
        "ac",
        lambda ctx, key: numbers.Base(
            value=10, label="Base", kind=numbers.COMPUTED, detail="sum", lines=(line,)
        ),
        kind=numbers.HAND,
    )
    ac = numbers.sheet_number(hero, "ac")
    assert (ac.total, ac.base_kind, ac.base.detail) == (12, numbers.COMPUTED, "sum")
    assert ac.effects[0] == line


def test_detail_reaches_working(club, hero):  # noqa: F811
    from character_build import panel_numbers

    numbers.register_base(
        "ac",
        lambda ctx, key: numbers.Base(value=10, label="Base", detail="10 + 2 Dex"),
        kind="hand",
    )
    assert panel_numbers.working(numbers.sheet_number(hero, "ac"))["base"]["detail"] == "10 + 2 Dex"


def test_worn_armor_makes_a_condition_count(club, hero):  # noqa: F811
    defense(club, hero)
    assert numbers.sheet_number(hero, "ac").total == 15
    numbers.register_base("ac", lambda ctx, key: numbers.Base(value=12, label="C"), kind="computed")
    numbers.register_worn(lambda character, state: FakeWorn(armor=True))
    ac = numbers.sheet_number(hero, "ac")
    assert ac.total == 13 and ac.effects[0].counted
    numbers.register_worn(lambda character, state: FakeWorn(armor=False))
    assert numbers.sheet_number(hero, "ac").total == 12


def test_worn_override_is_not_memoised(club, hero):  # noqa: F811
    defense(club, hero)
    numbers.register_base("ac", lambda ctx, key: numbers.Base(value=12, label="C"), kind="computed")
    token = request_memo._store.set({})
    try:
        plain = numbers.sheet_number(hero, "ac").total
        worn = numbers.sheet_number(hero, "ac", build=None) and numbers.sheet_numbers(
            hero, worn=FakeWorn(armor=True)
        )
        assert plain == 12 and worn[("ac", "")].total == 13
        assert numbers.sheet_number(hero, "ac").total == 12
    finally:
        request_memo._store.reset(token)


def test_ac_base_effect_changes_nothing_and_never_crashes(club, hero):  # noqa: F811
    before = {k: v.total for k, v in numbers.sheet_numbers(hero).items()}
    feature = grant(
        club,
        hero,
        [
            {
                "target": "ac_base",
                "amount": "ability_mod",
                "ability": "constitution",
                "condition": "no_armor",
            }
        ],
    )
    state = build.load_build(hero)
    assert {k: v.total for k, v in numbers.sheet_numbers(hero, build=state).items()} == before
    assert numbers.pending_sources(state) == []
    ctx = numbers.Context(
        hero,
        state,
        {},
        {"constitution": 3},
        2,
        worn=FakeWorn(),
        gathered=numbers._gather(state),
    )
    entries = ctx.entries("ac_base")
    assert [(e.label, e.amount, e.holds) for e in entries] == [(feature.name, 3, True)]
