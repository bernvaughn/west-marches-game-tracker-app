"""Exercise portrait key changes on rows from the previous schema."""

import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest

SCRIPT = dedent(
    """
    import django

    django.setup()

    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    before = [("player_characters", "0026_character_ability_method")]
    after = [("player_characters", "0027_character_portrait_keys")]
    expected = {
            "orc_barbarian": "orc_1",
            "halfling_bard": "halfling_1",
            "human_cleric": "human_1",
            "elf_druid": "elf_1",
            "dwarf_fighter": "dwarf_1",
            "human_monk": "human_2",
            "dragonborn_paladin": "dragonborn_1",
            "elf_ranger": "elf_2",
            "halfling_rogue": "halfling_2",
            "tiefling_sorcerer": "tiefling_1",
            "tiefling_warlock": "tiefling_2",
            "gnome_wizard": "gnome_1",
            "goliath_fighter": "goliath_1",
            "gnome_rogue": "gnome_2",
            "dwarf_cleric": "dwarf_2",
            "human_wizard": "human_3",
        "": "",
        "plum": "plum",
    }

    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    apps = migrate(before)
    club = apps.get_model("accounts", "Club").objects.create(name="Old Club", slug="old")
    user = apps.get_model("accounts", "User").objects.create(email="old@example.com")
    owner = apps.get_model("accounts", "Membership").objects.create(club=club, user=user)
    character = apps.get_model("player_characters", "Character")
    rows = {
        old: character.objects.create(club=club, owner=owner, name=old or "Blank", portrait=old).pk
        for old in expected
    }

    character = migrate(after).get_model("player_characters", "Character")
    actual = dict(character.objects.values_list("pk", "portrait"))
    assert actual == {pk: expected[old] for old, pk in rows.items()}, actual

    character = migrate(before).get_model("player_characters", "Character")
    actual = dict(character.objects.values_list("pk", "portrait"))
    assert actual == {pk: old for old, pk in rows.items()}, actual
    """
)


@pytest.mark.story("U813")
def test_portrait_keys_migrate_and_reverse_on_existing_rows(tmp_path):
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
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
