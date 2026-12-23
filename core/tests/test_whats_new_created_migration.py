"""Old downtime actions and quests keep their rows, with no created time (U1006)."""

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

    before = [("downtime", "0007_planned_goal_rewards"), ("quests", "0004_planned_goal_rewards")]
    after = [("downtime", "0008_downtimeaction_created"), ("quests", "0005_quest_created")]

    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    apps = migrate(before)
    club = apps.get_model("accounts", "Club").objects.create(name="Old Club", slug="old")
    action = apps.get_model("downtime", "DowntimeAction").objects.create(club=club, name="Job")
    quest = apps.get_model("quests", "Quest").objects.create(club=club, name="Hunt")

    apps = migrate(after)
    assert apps.get_model("downtime", "DowntimeAction").objects.get(pk=action.pk).created is None
    assert apps.get_model("quests", "Quest").objects.get(pk=quest.pk).created is None

    apps = migrate(before)
    assert apps.get_model("downtime", "DowntimeAction").objects.filter(pk=action.pk).exists()
    assert apps.get_model("quests", "Quest").objects.filter(pk=quest.pk).exists()
    """
)


@pytest.mark.story("U1006")
def test_old_rows_keep_null_created_through_migration(tmp_path):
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
