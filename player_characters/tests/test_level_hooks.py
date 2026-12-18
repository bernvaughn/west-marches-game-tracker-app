"""Tests for level hooks: every level writer calls them in its own transaction."""

import pytest

from accounts.models import Membership
from character_build.models import HitPointLevel
from character_options.models import CharacterClass
from player_characters import classes
from player_characters.models import Character, CharacterAddedClass

pytestmark = [pytest.mark.django_db, pytest.mark.story("U743")]


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def hook(character, *, before, after, by, row):
        seen.append(
            {"character": character, "before": before, "after": after, "by": by, "row": row}
        )

    monkeypatch.setattr(classes, "_LEVEL_HOOKS", [hook])
    return seen


@pytest.fixture
def fighter(club):
    return CharacterClass.objects.create(club=club, name="Fighter", hit_die=10)


@pytest.fixture
def wizard(club):
    return CharacterClass.objects.create(club=club, name="Wizard", hit_die=6)


@pytest.fixture
def hero(club, player, fighter):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club, owner=owner, name="Hero", class_option=fighter, char_class="Fighter", level=3
    )


@pytest.fixture
def by(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


def test_level_up_calls_the_hook_with_maps(hero, fighter, wizard, by, calls):
    row = classes.level_up(hero, to_level=5, classes=[None, wizard], by=by)
    (call,) = calls
    assert call["before"] == {fighter.pk: 3}
    assert call["after"] == {fighter.pk: 4, wizard.pk: 1}
    assert call["by"] == by
    assert call["row"] == row


def test_set_class_levels_calls_the_hook(hero, fighter, wizard, by, calls):
    row = classes.set_class_levels(hero, {None: 2, wizard.pk: 2}, by=by)
    (call,) = calls
    assert call["before"] == {fighter.pk: 3}
    assert call["after"] == {fighter.pk: 2, wizard.pk: 2}
    assert call["row"] == row and call["by"] == by


def test_set_class_levels_with_no_change_calls_no_hook(hero, by, calls):
    assert classes.set_class_levels(hero, {None: 3}, by=by) is None
    assert calls == []


def test_record_edit_calls_the_hook_when_a_row_is_written(hero, fighter, by, calls):
    snapshot = classes.edit_snapshot(hero)
    hero.level = 6
    row = classes.record_edit(hero, snapshot, by=by)
    (call,) = calls
    assert call["before"] == {fighter.pk: 3}
    assert call["after"] == {fighter.pk: 6}
    assert call["row"] == row


def test_record_edit_with_no_change_calls_no_hook(hero, by, calls):
    snapshot = classes.edit_snapshot(hero)
    assert classes.record_edit(hero, snapshot, by=by) is None
    assert calls == []


def test_a_custom_first_class_uses_the_key_none(club, player, by, calls):
    owner = Membership.objects.get(user=player, club=club)
    custom = Character.objects.create(
        club=club, owner=owner, name="C", char_class="Mystic", level=2
    )
    classes.level_up(custom, to_level=3, classes=[None], by=by)
    assert calls[0]["before"] == {None: 2}
    assert calls[0]["after"] == {None: 3}


def test_a_raising_hook_rolls_back_the_level_change(hero, by, monkeypatch):
    def boom(character, *, before, after, by, row):
        raise RuntimeError("no")

    monkeypatch.setattr(classes, "_LEVEL_HOOKS", [boom])
    with pytest.raises(RuntimeError):
        classes.level_up(hero, to_level=4, classes=[None], by=by)
    hero.refresh_from_db()
    assert hero.level == 3
    assert not CharacterAddedClass.objects.exists()
    assert not HitPointLevel.objects.exists()


def test_register_ignores_a_repeat(monkeypatch):
    monkeypatch.setattr(classes, "_LEVEL_HOOKS", [])

    def hook(character, **kw):
        return None

    classes.register_level_hook(hook)
    classes.register_level_hook(hook)
    assert classes._LEVEL_HOOKS == [hook]


def test_the_hit_point_hook_is_registered():
    from character_build import hp_levels

    assert hp_levels.on_level_change in classes._LEVEL_HOOKS
