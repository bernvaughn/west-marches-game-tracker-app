import datetime
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from accounts.models import Club, User
from core import catch_up
from core.catch_up import ENTRIES, missing_for, record_catch_up
from core.models import ClubCatchUp
from sandbox.models import DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U504")]


def _old(club):
    Club.objects.filter(pk=club.pk).update(
        created=datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    )
    club.refresh_from_db()
    return club


def _keys(club):
    return [e.key for e in missing_for(club)]


def _run(name, *args):
    out, err = StringIO(), StringIO()
    call_command(name, *args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def test_registry_shape():
    assert len(ENTRIES) == 52
    assert len({e.key for e in ENTRIES}) == len(ENTRIES)
    for e in ENTRIES:
        assert e.command in e.run
    assert next(e for e in ENTRIES if e.command == "assign_club_owners").done is not None
    table = Path("docs/EXISTING_CLUBS.md").read_text().split("## Running a command")[0]
    for key in catch_up.KEYS:
        assert f"`{key}`" in table


def test_missing_for_rules(club):
    _old(club)
    assert "general_store" in _keys(club)
    ClubCatchUp.objects.create(club=club, key="general_store")
    assert "general_store" not in _keys(club)
    assert "club_owner" in _keys(club)
    club.owner = User.objects.create_user("o@example.com", password="pw", display_name="O")
    assert "club_owner" not in _keys(club)


def test_new_club_needs_nothing(club):
    assert _keys(club) == []
    entry = next(e for e in ENTRIES if e.key == "general_store")
    Club.objects.filter(pk=club.pk).update(
        created=datetime.datetime.combine(entry.from_date, datetime.time(0, 0), datetime.UTC)
    )
    club.refresh_from_db()
    assert "general_store" not in _keys(club)


def test_record_catch_up(club):
    with override_settings(APP_VERSION="v1.2.3"):
        keys = record_catch_up(club, "seed_item_weights")
        record_catch_up(club, "seed_item_weights")
    assert keys == ["item_weights_gear", "item_weights_all", "bundle_weights", "srd_item_weights"]
    rows = ClubCatchUp.objects.filter(club=club)
    assert rows.count() == 4
    assert {(r.source, r.app_version) for r in rows} == {("command", "v1.2.3")}
    with pytest.raises(ValueError):
        record_catch_up(club, "no_such_command")


def test_report_lists_missing(club):
    _old(club)
    out, _ = _run("catch_up_report")
    assert out.splitlines()[0] == "club-a"
    assert "manage.py seed_general_store --club club-a" in out
    assert "General Store (Mabel Packwell)" in out


def test_report_skips_sandbox_and_narrows(club, other_club):
    _old(club)
    _old(other_club)
    visitor = User.objects.create_user("v@example.com", password="pw", display_name="V")
    DemoSandbox.objects.create(slot=1, club=other_club, visitor=visitor)
    out, _ = _run("catch_up_report")
    assert "club-b" not in out
    out, _ = _run("catch_up_report", "--club", "club-b")
    assert "demo sandbox" in out
    out, err = _run("catch_up_report", "--club", "nope")
    assert "No club with slug nope." in err


def test_report_up_to_date_and_read_only(club):
    out, _ = _run("catch_up_report")
    assert "All clubs are up to date." in out
    _old(club)
    with CaptureQueriesContext(connection) as ctx:
        _run("catch_up_report")
    assert not [
        q
        for q in ctx.captured_queries
        if q["sql"].split()[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]


def test_mark_dry_run_and_apply(club):
    _old(club)
    out, _ = _run("catch_up_mark", "general_store", "--club", "club-a")
    assert "Dry run. 1 clubs would be marked general_store." in out
    assert not ClubCatchUp.objects.exists()
    out, _ = _run("catch_up_mark", "general_store", "--club", "club-a", "--apply")
    assert "Marked general_store on 1 clubs." in out
    assert ClubCatchUp.objects.get().source == "manual"
    out, _ = _run("catch_up_mark", "general_store", "--all", "--apply")
    assert "No clubs need general_store." in out


def test_mark_unknown_key_lists_keys(club):
    with pytest.raises(CommandError) as exc:
        _run("catch_up_mark", "bogus", "--all")
    assert "general_store" in str(exc.value)


def test_mark_all_skips_sandbox(club, other_club):
    _old(club)
    _old(other_club)
    visitor = User.objects.create_user("v@example.com", password="pw", display_name="V")
    DemoSandbox.objects.create(slot=1, club=other_club, visitor=visitor)
    _run("catch_up_mark", "item_tags", "--all", "--apply")
    assert list(ClubCatchUp.objects.values_list("club__slug", flat=True)) == ["club-a"]


def test_keys_constant():
    assert catch_up.KEYS == tuple(e.key for e in ENTRIES)
