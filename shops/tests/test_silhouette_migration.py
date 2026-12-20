"""Old shops keep their silhouette through the choices-only migration."""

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

    before = [("shops", "0015_alter_shop_color")]
    after = [("shops", "0016_alter_shop_silhouette")]
    old_keys = [
        "hooded_trader", "dwarf_smith", "robed_mage", "halfling_grocer", "elf_fletcher",
        "burly_innkeeper", "old_alchemist", "goblin_peddler", "wandering_bard",
        "veiled_merchant",
    ]

    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    apps = migrate(before)
    club = apps.get_model("accounts", "Club").objects.create(name="Old Club", slug="old")
    shop = apps.get_model("shops", "Shop")
    rows = {
        key: shop.objects.create(club=club, name=key, silhouette=key).pk for key in old_keys
    }

    for target in (after, before):
        shop = migrate(target).get_model("shops", "Shop")
        actual = dict(shop.objects.values_list("pk", "silhouette"))
        assert actual == {pk: key for key, pk in rows.items()}, actual
    """
)


@pytest.mark.story("U843")
def test_existing_shops_keep_silhouette_through_migration(tmp_path):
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
