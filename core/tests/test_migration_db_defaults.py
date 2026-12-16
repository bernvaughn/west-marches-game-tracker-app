"""A new NOT NULL column needs a `db_default`, so that the previous release can still insert.

After a code rollback the older code does not know the new column. It leaves the column out of
its INSERT. Without a database default the insert fails. The test checks every migration of
the local apps above the number in `GRANDFATHERED`.
"""

from pathlib import Path

import pytest
from django.apps import apps
from django.conf import settings
from django.db import migrations, models
from django.db.migrations.loader import MigrationLoader
from django.test import override_settings

pytestmark = pytest.mark.story("U497")

# Highest migration number per local app when story U497 merged. Older ones are not checked.
GRANDFATHERED = {
    "accounts": 17,
    "agent_access": 11,
    "character_build": 2,
    "character_options": 6,
    "core": 1,
    "downtime": 4,
    "items": 23,
    "ledger": 6,
    "mail": 6,
    "map": 5,
    "newsletter": 2,
    "pets": 1,
    "play_sessions": 8,
    "player_characters": 23,
    "player_items": 1,
    "quests": 3,
    "sandbox": 1,
    "shops": 13,
    "starting_equipment": 10,
    "wishlist": 1,
}


def _needs_default(field):
    return not (
        field.null
        or field.many_to_many
        or field.primary_key
        or field.db_default is not models.NOT_PROVIDED
    )


def find_violations(app, name, migration, grandfathered, old_field_lookup):
    """Return one message per new NOT NULL column without `db_default`."""
    try:
        number = int(name.split("_", 1)[0])
    except ValueError:
        return []
    if number <= grandfathered.get(app, 0):
        return []
    messages = []
    for op in migration.operations:
        if not isinstance(op, (migrations.AddField, migrations.AlterField)):
            continue
        if not _needs_default(op.field):
            continue
        if isinstance(op, migrations.AlterField):
            old = old_field_lookup(op.model_name, op.name)
            # A column that was already NOT NULL without db_default exists, so old code fills it.
            if old is not None and not old.null and old.db_default is models.NOT_PROVIDED:
                continue
        messages.append(
            f"{app}.{name}: {op.model_name}.{op.name} is NOT NULL with no db_default. "
            "Add db_default so that the previous release can still insert rows."
        )
    return messages


def _local_apps():
    base = Path(settings.BASE_DIR).resolve()
    return {cfg.label for cfg in apps.get_app_configs() if Path(cfg.path).resolve().parent == base}


@override_settings(MIGRATION_MODULES={})
def test_new_not_null_columns_have_db_default():
    loader = MigrationLoader(None, ignore_no_migrations=True)
    assert ("accounts", "0001_initial") in loader.disk_migrations
    local = _local_apps()
    messages = []
    for (app, name), migration in sorted(loader.disk_migrations.items()):
        if app not in local:
            continue

        def lookup(model_name, field_name, app=app, name=name):
            state = loader.project_state((app, name), at_end=False)
            try:
                return state.models[app, model_name.lower()].get_field(field_name)
            except (KeyError, Exception):
                return None

        messages += find_violations(app, name, migration, GRANDFATHERED, lookup)
    assert not messages, "\n".join(messages)


def _fake(**kwargs):
    migration = migrations.Migration("0999_fake", "accounts")
    migration.operations = [
        migrations.AddField(
            "user", "nickname", models.CharField(max_length=10, default="x", **kwargs)
        )
    ]
    return migration


def test_guard_catches_add_field_without_db_default():
    messages = find_violations("accounts", "0999_fake", _fake(), GRANDFATHERED, lambda m, f: None)
    assert len(messages) == 1
    for word in ("accounts", "0999_fake", "nickname", "db_default"):
        assert word in messages[0]


def test_guard_accepts_add_field_with_db_default():
    fake = _fake(db_default="x")
    assert find_violations("accounts", "0999_fake", fake, GRANDFATHERED, lambda m, f: None) == []


def _alter(old_field, new_field):
    migration = migrations.Migration("0999_fake", "accounts")
    migration.operations = [migrations.AlterField("user", "nickname", new_field)]
    return find_violations(
        "accounts", "0999_fake", migration, GRANDFATHERED, lambda m, f: old_field
    )


def test_guard_ignores_alter_of_old_not_null_column():
    old = models.CharField(max_length=10, default="x")
    assert _alter(old, models.CharField(max_length=20, default="x")) == []


def test_guard_catches_alter_of_nullable_column_to_not_null():
    old = models.CharField(max_length=10, null=True)
    messages = _alter(old, models.CharField(max_length=10, default="x"))
    assert len(messages) == 1
    assert "nickname" in messages[0]


def test_guard_catches_alter_that_drops_db_default():
    old = models.CharField(max_length=10, default="x", db_default="x")
    assert len(_alter(old, models.CharField(max_length=10, default="x"))) == 1
