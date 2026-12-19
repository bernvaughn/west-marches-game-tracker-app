"""Migration 0004 on a database from the previous release, built with the executor."""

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

    target = [("character_build", "0003_parts_and_adjustments")]
    executor = MigrationExecutor(connection)
    executor.migrate(target)
    apps = executor.loader.project_state(target).apps
    User = apps.get_model("accounts", "User")
    Club = apps.get_model("accounts", "Club")
    Membership = apps.get_model("accounts", "Membership")
    Character = apps.get_model("player_characters", "Character")
    user = User.objects.create(email="old@example.com")
    club = Club.objects.create(name="Old", slug="old")
    member = Membership.objects.create(user=user, club=club)
    Character.objects.create(
        club=club, owner=member, name="With Wisdom", wisdom=14, perception_bonus=5
    )
    Character.objects.create(
        club=club, owner=member, name="Blank Wisdom", wisdom=None, perception_bonus=3
    )
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    from character_build.models import NumberAdjustment
    rows = NumberAdjustment.objects.filter(target="passive_perception")
    print("ROWS", sorted(rows.values_list("character__name", flat=True)))
    """
)


@pytest.mark.story("U714")
def test_migration_0004_runs_on_rows_from_the_previous_release(tmp_path):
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
    assert "ROWS ['With Wisdom']" in result.stdout, result.stdout
