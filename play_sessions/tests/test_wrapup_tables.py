from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import Membership
from ledger.models import LedgerEntry
from ledger.services import Line
from play_sessions import core, haul, tables
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
)
from play_sessions.services_attendance import SeatTaken, save_attendance, save_table_attendance
from play_sessions.wrapup import (
    WrapupData,
    WrapupError,
    WrapupExists,
    save_wrapup,
    undo_wrapup,
)
from play_sessions.wrapup_forms import WrapupForm
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U993")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(days=1)
    )


@pytest.fixture
def chars(club, session, player, other_player):
    mine = Membership.objects.get(user=player, club=club)
    theirs = Membership.objects.get(user=other_player, club=club)
    made = {
        "a": Character.objects.create(club=club, owner=mine, name="Aria"),
        "b": Character.objects.create(club=club, owner=mine, name="Bran"),
        "c": Character.objects.create(club=club, owner=theirs, name="Cora"),
        "d": Character.objects.create(club=club, owner=theirs, name="Dane"),
    }
    for member in (mine, theirs):
        PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    return made


@pytest.fixture
def table_b(session, game_master):
    return SessionTable.objects.create(session=session, gm=game_master)


@pytest.fixture
def default(session):
    return tables.default_table(session)


def _data(*played, **extra):
    return WrapupData(played={c: True for c in played}, **extra)


def _seats(session):
    return {
        a.character.name: (a.played, a.table_id)
        for a in SessionAttendance.objects.filter(session=session).select_related("character")
    }


def test_two_tables_save_and_do_not_touch_each_other(
    session, chars, default, table_b, game_master, club_admin
):
    first = save_wrapup(session, club_admin, _data(chars["a"], xp={chars["a"]: 100}), table=default)
    before = _seats(session)
    second = save_wrapup(
        session, game_master, _data(chars["c"], xp={chars["c"]: 50}), table=table_b
    )
    assert first.table == default
    assert second.table == table_b
    after = _seats(session)
    assert after["Aria"] == before["Aria"] == (True, default.pk)
    assert after["Cora"] == (True, table_b.pk)
    for c in ("a", "c"):
        chars[c].refresh_from_db()
    assert chars["a"].xp == 100
    assert chars["c"].xp == 50


def test_second_save_of_same_table_refused_other_table_still_saves(
    session, chars, default, table_b, game_master
):
    save_wrapup(session, game_master, _data(chars["a"]), table=default)
    with pytest.raises(WrapupExists):
        save_wrapup(session, game_master, _data(chars["a"]), table=default)
    save_wrapup(session, game_master, _data(chars["c"]), table=table_b)


def test_no_table_means_default_table(session, chars, default, game_master):
    wrapup = save_wrapup(session, game_master, _data(chars["a"]))
    assert wrapup.table == default


def test_seat_taken_names_the_gm_and_untick_frees_the_seat(
    session, chars, default, table_b, game_master, club_admin
):
    save_table_attendance(table_b, {chars["c"].pk}, game_master)
    with pytest.raises(SeatTaken) as exc:
        save_table_attendance(default, {chars["c"].pk}, club_admin)
    assert str(game_master) in str(exc.value)
    with pytest.raises(WrapupError, match=str(game_master)):
        save_wrapup(session, club_admin, _data(chars["c"]), table=default)
    save_table_attendance(table_b, set(), game_master)
    save_table_attendance(default, {chars["c"].pk}, club_admin)
    assert _seats(session)["Cora"] == (True, default.pk)


def test_attendance_signal_once_with_changed_characters(
    session, chars, default, table_b, game_master
):
    calls = []

    def receiver(sender, **kwargs):
        calls.append(kwargs["characters"])

    core.attendance_saved.connect(receiver, weak=False)
    try:
        save_table_attendance(default, {chars["a"].pk}, game_master)
        save_table_attendance(table_b, {chars["c"].pk}, game_master)
    finally:
        core.attendance_saved.disconnect(receiver)
    assert len(calls) == 2
    assert calls[1] == [chars["c"]] or {c.pk for c in calls[1]} == {chars["c"].pk, chars["d"].pk}
    assert chars["a"] not in calls[1]
    assert chars["b"] not in calls[1]


def test_save_attendance_leaves_named_table_seats_alone(session, chars, table_b, game_master, club):
    save_table_attendance(table_b, {chars["c"].pk}, game_master)
    save_attendance(session, {chars["a"].pk, chars["c"].pk}, game_master, club)
    seats = _seats(session)
    assert seats["Cora"] == (True, table_b.pk)
    assert seats["Aria"][0] is True


def test_undo_one_table_keeps_the_other(session, chars, default, table_b, game_master, item):
    first = save_wrapup(
        session,
        game_master,
        _data(
            chars["a"],
            loot={chars["a"]: [Line(coins=100), Line(item=item, quantity=1)]},
            xp={chars["a"]: 100},
            points={chars["a"]: 3},
        ),
        table=default,
    )
    save_wrapup(
        session,
        game_master,
        _data(
            chars["c"],
            loot={chars["c"]: [Line(coins=200)]},
            xp={chars["c"]: 70},
            points={chars["c"]: 4},
        ),
        table=table_b,
    )
    undo_wrapup(first, game_master)

    other = LedgerEntry.objects.filter(character=chars["c"], kind="award")
    assert other.count() == 1
    assert not LedgerEntry.objects.filter(character=chars["c"], kind="reversal").exists()
    assert LedgerEntry.objects.filter(character=chars["a"], kind="reversal").exists()
    chars["a"].refresh_from_db()
    chars["c"].refresh_from_db()
    assert chars["a"].xp == 0
    assert chars["c"].xp == 70
    from downtime.models import DowntimePointEntry

    assert not DowntimePointEntry.objects.filter(character=chars["c"], kind="remove").exists()
    assert DowntimePointEntry.objects.filter(character=chars["a"], kind="remove").exists()
    assert tables.table_wrapup(table_b) is not None
    assert tables.table_wrapup(default) is None


def test_recap_named_table_only_default_writes_both(session, chars, default, table_b, game_master):
    save_wrapup(session, game_master, _data(chars["c"], recap="B recap"), table=table_b)
    session.refresh_from_db()
    table_b.refresh_from_db()
    assert table_b.recap == "B recap"
    assert session.recap == ""
    save_wrapup(session, game_master, _data(chars["a"], recap="Club recap"), table=default)
    session.refresh_from_db()
    default.refresh_from_db()
    assert default.recap == session.recap == "Club recap"


def test_form_lists_only_the_tables_characters(session, chars, club, default, table_b, game_master):
    save_table_attendance(default, {chars["a"].pk}, game_master)
    form = WrapupForm(session=session, club=club, table=table_b)
    names = {row.character.name for row in form.rows}
    assert "Aria" not in names
    assert {"Bran", "Cora", "Dane"} <= names
    form = WrapupForm(session=session, club=club, table=default)
    assert "Aria" in {row.character.name for row in form.rows}


def test_initial_from_payload_fills_the_form(session, chars, club, table_b, item):
    form = WrapupForm(session=session, club=club, table=table_b)
    form.initial_from_payload(
        {
            "played": [chars["c"].pk],
            "characters": [
                {
                    "character_id": chars["c"].pk,
                    "xp": 300,
                    "points": 2,
                    "coins_cp": 500,
                    "items": [{"item_id": item.pk, "quantity": 2}],
                },
                {"character_id": 999999, "xp": 5},
            ],
            "recap": "Cleared the ruins.",
        }
    )
    pk = chars["c"].pk
    row = next(r for r in form.rows if r.character.pk == pk)
    assert row.is_played
    assert row.xp.value() == 300
    if row.points:
        assert row.points.value() == 2
    assert row.coins.value() == 500
    assert row.formset.forms[0]["item"].value() in (item.pk, str(item.pk))
    assert row.formset.forms[0]["quantity"].value() == 2
    assert form["recap"].value() == "Cleared the ruins."
    other = next(r for r in form.rows if r.character.pk == chars["d"].pk)
    assert not other.is_played


def test_haul_rows_cover_every_tables_wrapup(session, chars, default, table_b, game_master):
    save_wrapup(session, game_master, _data(chars["a"], xp={chars["a"]: 10}), table=default)
    save_wrapup(session, game_master, _data(chars["c"], xp={chars["c"]: 20}), table=table_b)
    names = {r["character"].name for r in haul.rows(session)}
    assert names == {"Aria", "Cora"}
    only = haul.rows(session, table=table_b)
    assert [r["character"].name for r in only] == ["Cora"]
