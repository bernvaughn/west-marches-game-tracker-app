"""The magic starting allowance follows the level a character was made at (U1069)."""

import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

from accounts.models import Membership
from player_characters import classes
from player_characters.life import inventory_lock_reason
from player_characters.models import Character
from starting_equipment.magic import ensure_slots, magic_claim_done, starting_level_of
from starting_equipment.models import MagicStartingSlot

pytestmark = pytest.mark.django_db


def _make(club, player, level):
    return Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=player, club=club),
        name=f"Made at {level}",
        char_class="Fighter",
        level=level,
    )


def _level_up(character, club, player, to_level):
    by = Membership.objects.get(user=player, club=club)
    classes.level_up(
        character,
        to_level=to_level,
        classes=[None] * (to_level - character.level),
        by=by,
    )


@pytest.mark.story("U1069")
def test_level_one_character_levels_up_without_lock(club, player, magic_template):
    char = _make(club, player, 1)
    _level_up(char, club, player, 2)
    _level_up(char, club, player, 3)
    char.refresh_from_db()
    assert char.level == 3
    assert char.starting_level == 1
    assert starting_level_of(char) == 1
    assert magic_claim_done(char) is True
    assert inventory_lock_reason(char) == ""
    assert ensure_slots(char, magic_template) == []


@pytest.mark.story("U1069")
def test_level_three_character_keeps_allowance_and_step(club, player, magic_template):
    char = _make(club, player, 3)
    assert magic_claim_done(char) is False
    assert inventory_lock_reason(char) != ""
    slots = ensure_slots(char, magic_template)
    assert [(s.rarity, s.position) for s in slots] == [("common", 1)]
    _level_up(char, club, player, 5)
    char.refresh_from_db()
    assert char.starting_level == 3
    assert MagicStartingSlot.objects.filter(character=char).count() == 1
    assert magic_claim_done(char) is False


SCRIPT = dedent(
    """
    import django

    django.setup()

    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    before = [
        ("player_characters", "0029_character_size"),
        ("starting_equipment", "0011_line_choice_option_coins"),
    ]
    after = [("player_characters", "0030_character_starting_level")]

    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    apps = migrate(before)
    Club = apps.get_model("accounts", "Club")
    club = Club.objects.create(name="Old Club", slug="old")
    user = apps.get_model("accounts", "User").objects.create(email="old@example.com")
    owner = apps.get_model("accounts", "Membership").objects.create(club=club, user=user)
    template = apps.get_model("starting_equipment", "StartingEquipmentTemplate").objects.create(
        club=club, name="T", is_active=True
    )
    Entitlement = apps.get_model("starting_equipment", "MagicEntitlement")
    Band = dict(template=template, count=1)
    Entitlement.objects.create(min_level=2, max_level=4, rarity="common", **Band)
    Entitlement.objects.create(min_level=5, max_level=10, rarity="uncommon", **Band)
    Entitlement.objects.create(min_level=5, max_level=10, rarity="common", **Band)
    Character = apps.get_model("player_characters", "Character")
    Change = apps.get_model("player_characters", "CharacterLevelChange")
    Slot = apps.get_model("starting_equipment", "MagicStartingSlot")

    def make(name, level, before_level=None):
        c = Character.objects.create(club=club, owner=owner, name=name, level=level)
        if before_level is not None:
            Change.objects.create(
                character=c, kind="level_up", total_before=before_level, total_after=level
            )
        return c

    a = make("a", 2, 1)
    Slot.objects.create(character=a, rarity="common", position=1, state="open")
    b = make("b", 2, 1)
    Slot.objects.create(character=b, rarity="common", position=1, state="open")
    item = apps.get_model("items", "Item").objects.create(club=club, name="Rope", rarity="common")
    Slot.objects.create(character=b, rarity="common", position=2, state="picked", item=item)
    req_slot = Slot.objects.create(character=b, rarity="uncommon", position=1, state="requested")
    request = apps.get_model("starting_equipment", "MagicItemRequest").objects.create(
        club=club, character=b, slot=req_slot, name="Ring", description="A ring"
    )
    req_slot.request = request
    req_slot.save()
    c = make("c", 5, 3)
    Slot.objects.create(character=c, rarity="common", position=1, state="open")
    Slot.objects.create(character=c, rarity="uncommon", position=1, state="open")
    d = make("d", 5)
    Slot.objects.create(character=d, rarity="common", position=1, state="open")
    Slot.objects.create(character=d, rarity="uncommon", position=1, state="open")

    apps = migrate(after)
    Character = apps.get_model("player_characters", "Character")
    Slot = apps.get_model("starting_equipment", "MagicStartingSlot")

    def start(pk):
        return Character.objects.get(pk=pk).starting_level

    def slots(pk):
        return sorted(
            Slot.objects.filter(character_id=pk).values_list("rarity", "position", "state")
        )

    assert start(a.pk) == 1 and slots(a.pk) == [], slots(a.pk)
    assert start(b.pk) == 1
    assert slots(b.pk) == [("common", 2, "picked"), ("uncommon", 1, "requested")], slots(b.pk)
    assert start(c.pk) == 3 and slots(c.pk) == [("common", 1, "open")], slots(c.pk)
    assert start(d.pk) is None and len(slots(d.pk)) == 2
    """
)


@pytest.mark.story("U1069")
def test_migration_unlocks_old_characters_and_keeps_claimed_slots(tmp_path):
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": "1",
        "DATABASE_PATH": str(tmp_path / "db.sqlite3"),
    }
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=Path(__file__).resolve().parents[2],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
