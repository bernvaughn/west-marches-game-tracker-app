"""Migration 0030 on a database from the previous release, built with the executor."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

SCRIPT = textwrap.dedent(
    """
    import os
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    import django
    django.setup()
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    old = [("character_options", "0028_srd_edited_option_rows")]
    executor = MigrationExecutor(connection)
    executor.migrate(old)
    apps = executor.loader.project_state(old).apps
    Club = apps.get_model("accounts", "Club")
    CharacterClass = apps.get_model("character_options", "CharacterClass")
    Species = apps.get_model("character_options", "Species")
    Background = apps.get_model("character_options", "Background")
    club = Club.objects.create(name="Old", slug="old")
    CharacterClass.objects.create(club=club, name="Fighter")
    Species.objects.create(club=club, name="elf")
    Species.objects.create(club=club, name="Starfolk")
    Background.objects.create(club=club, name="Acolyte")

    mid = [("character_options", "0029_option_summary")]
    executor = MigrationExecutor(connection)
    executor.migrate(mid)
    apps = executor.loader.project_state(mid).apps
    apps.get_model("character_options", "Background").objects.filter(name="Acolyte").update(
        summary="Our own line."
    )

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    from character_options.models import Background, CharacterClass, Species
    print("FIGHTER", repr(CharacterClass.objects.get(name="Fighter").summary))
    print("ELF", repr(Species.objects.get(name="elf").summary))
    print("ACOLYTE", repr(Background.objects.get(name="Acolyte").summary))
    print("STARFOLK", repr(Species.objects.get(name="Starfolk").summary))
    """
)


@pytest.mark.story("U923")
def test_migration_0030_fills_default_lines_and_keeps_club_lines(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    env.update(DJANGO_DEBUG="1", DATABASE_PATH=str(tmp_path / "db.sqlite3"))
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    out = result.stdout
    assert "FIGHTER 'tough, good with any weapon.'" in out, out
    assert "ELF 'graceful, sees in the dark and does not need sleep.'" in out, out
    assert "ACOLYTE 'Our own line.'" in out, out
    assert "STARFOLK ''" in out, out
