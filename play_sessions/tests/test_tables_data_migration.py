"""Migration 0016 on a database from the previous release, built with the executor."""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

SCRIPT = textwrap.dedent(
    """
    import importlib, json, os
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
    import django
    django.setup()
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.utils import timezone

    before = [("play_sessions", "0014_sessionsettings_new_character_points")]
    executor = MigrationExecutor(connection)
    executor.migrate(before)
    apps = executor.loader.project_state(before).apps
    User = apps.get_model("accounts", "User")
    Club = apps.get_model("accounts", "Club")
    Membership = apps.get_model("accounts", "Membership")
    Character = apps.get_model("player_characters", "Character")
    PlaySession = apps.get_model("play_sessions", "PlaySession")
    Attendance = apps.get_model("play_sessions", "SessionAttendance")
    Wrapup = apps.get_model("play_sessions", "SessionWrapup")
    now = timezone.now()
    user = User.objects.create(email="old@example.com")
    club = Club.objects.create(name="Old", slug="old")
    member = Membership.objects.create(user=user, club=club)
    chars = [
        Character.objects.create(club=club, owner=member, name=f"C{i}") for i in range(3)
    ]

    def make(title, recap="", cancelled=False):
        return PlaySession.objects.create(
            club=club, title=title, starts_at=now, recap=recap, cancelled=cancelled
        )

    def seat(session, character, played):
        return Attendance.objects.create(session=session, character=character, played=played)

    a = make("A", "A recap")
    seat(a, chars[0], True)
    seat(a, chars[1], True)
    seat(a, chars[2], False)
    Wrapup.objects.create(session=a, created_by=user)
    b = make("B", "")
    seat(b, chars[0], True)
    Wrapup.objects.create(session=b, created_by=user, undone_at=now, undone_by=user)
    Wrapup.objects.create(session=b, created_by=user)
    c = make("C")
    seat(c, chars[0], False)
    seat(c, chars[1], False)
    d = make("D", "", cancelled=True)
    seat(d, chars[0], True)
    names = {"A": a.pk, "B": b.pk, "C": c.pk, "D": d.pk}

    def snapshot(apps):
        Table = apps.get_model("play_sessions", "SessionTable")
        Att = apps.get_model("play_sessions", "SessionAttendance")
        Wr = apps.get_model("play_sessions", "SessionWrapup")
        out = {}
        for name, pk in names.items():
            tables = list(Table.objects.filter(session_id=pk))
            defaults = [t for t in tables if t.is_default and t.gm_id is None]
            default_pk = defaults[0].pk if defaults else None
            out[name] = {
                "tables": len(tables),
                "defaults": len(defaults),
                "recap": defaults[0].recap if defaults else None,
                "seats": sorted(
                    (s.played, s.table_id == default_pk, s.table_id is None)
                    for s in Att.objects.filter(session_id=pk)
                ),
                "wrapups": sorted(
                    (w.undone_at is not None, w.table_id == default_pk)
                    for w in Wr.objects.filter(session_id=pk)
                ),
            }
        return out

    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    leaf = executor.loader.graph.leaf_nodes()
    executor.migrate(leaf)
    leaf_apps = executor.loader.project_state(leaf).apps
    first = snapshot(leaf_apps)
    module = importlib.import_module("play_sessions.migrations.0016_move_sessions_onto_tables")
    module.forward(leaf_apps, None)
    second = snapshot(leaf_apps)

    back = [("play_sessions", "0015_session_tables")]
    executor = MigrationExecutor(connection)
    executor.migrate(back)
    back_apps = executor.loader.project_state(back).apps
    Table = back_apps.get_model("play_sessions", "SessionTable")
    Att = back_apps.get_model("play_sessions", "SessionAttendance")
    Wr = back_apps.get_model("play_sessions", "SessionWrapup")
    backward = {
        "tables": Table.objects.count(),
        "seats_with_table": Att.objects.filter(table__isnull=False).count(),
        "wrapups_with_table": Wr.objects.filter(table__isnull=False).count(),
        "rows": Att.objects.count() + Wr.objects.count(),
    }
    print("RESULT " + json.dumps({"first": first, "second": second, "backward": backward}))
    """
)


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    env.update(
        DJANGO_DEBUG="1",
        DATABASE_PATH=str(tmp_path_factory.mktemp("migration") / "db.sqlite3"),
    )
    proc = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    line = next(x for x in proc.stdout.splitlines() if x.startswith("RESULT "))
    return json.loads(line[len("RESULT ") :])


@pytest.mark.story("U992")
def test_every_session_gets_one_default_table_without_a_gm(result):
    for name, row in result["first"].items():
        assert row["tables"] == 1 and row["defaults"] == 1, name


@pytest.mark.story("U992")
def test_played_rows_get_the_table_and_absent_rows_stay_bare(result):
    first = result["first"]
    assert first["A"]["seats"] == [[False, False, True], [True, True, False], [True, True, False]]
    assert first["B"]["seats"] == [[True, True, False]]
    assert first["C"]["seats"] == [[False, False, True], [False, False, True]]
    assert first["D"]["seats"] == [[True, True, False]]


@pytest.mark.story("U992")
def test_active_and_undone_wrapups_get_the_table(result):
    first = result["first"]
    assert first["A"]["wrapups"] == [[False, True]]
    assert first["B"]["wrapups"] == [[False, True], [True, True]]
    assert first["C"]["wrapups"] == [] and first["D"]["wrapups"] == []


@pytest.mark.story("U992")
def test_recap_is_copied_to_the_default_table(result):
    first = result["first"]
    assert first["A"]["recap"] == "A recap"
    assert first["B"]["recap"] == "" and first["C"]["recap"] == ""


@pytest.mark.story("U992")
def test_second_run_changes_nothing_and_backward_clears_everything(result):
    assert result["second"] == result["first"]
    assert result["backward"] == {
        "tables": 0,
        "seats_with_table": 0,
        "wrapups_with_table": 0,
        "rows": 10,
    }
