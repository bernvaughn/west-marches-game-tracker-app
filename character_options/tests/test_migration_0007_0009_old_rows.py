"""Migrations 0007 and 0009 on a database from the previous release, built with the executor."""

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

    target = [("character_options", "0006_optionfeature_uses_recharge_level_table")]
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    apps = executor.loader.project_state(target).apps
    Club = apps.get_model("accounts", "Club")
    CharacterClass = apps.get_model("character_options", "CharacterClass")
    OptionFeature = apps.get_model("character_options", "OptionFeature")
    Species = apps.get_model("character_options", "Species")
    club = Club.objects.create(name="Old", slug="old")
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    seeded = "Choose a Fighter subclass. The SRD has Champion."
    for name, text in (("Seeded", seeded), ("Edited", seeded + " Our club adds more.")):
        OptionFeature.objects.create(
            club=club, character_class=fighter, name=name, choice_kind="subclass",
            description=text,
        )
    half_elf = Species.objects.create(club=club, name="Half-Elf")
    OptionFeature.objects.create(
        club=club, species=half_elf, name="Ability Score Increase", level=1, is_srd=True,
        edition="",
        description="Your Charisma score increases by 2, and two other scores of your choice by 1.",
    )
    Species.objects.create(club=club, name="Aasimar", edition="2024")
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    from character_options.models import OptionFeature, Species
    for row in OptionFeature.objects.filter(choice_kind="subclass").order_by("name"):
        print("TEXT", row.name, "=", row.description)
    asi = OptionFeature.objects.get(species__name="Half-Elf")
    print("ASI", repr(asi.edition))
    print("AASIMAR", repr(Species.objects.get(name="Aasimar").edition))
    """
)


@pytest.mark.story("U455")
@pytest.mark.story("U518")
def test_migrations_0007_and_0009_run_on_rows_from_the_previous_release(tmp_path):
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
    assert "TEXT Edited = Choose a Fighter subclass. The SRD has Champion. Our club" in out, out
    assert "TEXT Seeded = Choose a Fighter subclass.\n" in out, out
    assert "ASI '2014'" in out, out
    assert "AASIMAR ''" in out, out
