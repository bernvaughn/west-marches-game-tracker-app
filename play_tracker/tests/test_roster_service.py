"""The GM table roster service: rows, sort and saving rules."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory
from django.utils import timezone

from accounts.models import Membership
from core import request_memo
from play_sessions.models import PlaySession
from play_tracker import roster
from play_tracker.models import PlayCopy, RosterRow
from player_characters.models import Character

pytestmark = pytest.mark.django_db

S_SEE, S_TRACK = "U1026", "U1027"


@pytest.fixture
def session(club):
    return PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())


@pytest.fixture
def member(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


@pytest.fixture
def request_for(club, game_master):
    def _make(user=game_master, the_club=club):
        req = RequestFactory().get("/")
        req.user, req.club = user, the_club
        req.membership = Membership.objects.filter(user=user, club=the_club).first()
        return req

    return _make


@pytest.fixture
def memo():
    token = request_memo._store.set({})
    yield
    request_memo._store.reset(token)


def _char(club, player, name):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name=name)


@pytest.mark.story(S_SEE)
def test_rows_list_characters_then_four_guests(club, player, session, request_for, memo):
    char = _char(club, player, "Aria")
    rows = roster.roster_rows(request_for(), session, [char])
    assert [r["key"] for r in rows] == [f"c{char.pk}", "g1", "g2", "g3", "g4"]
    first = rows[0]
    assert first["name"] == "Aria"
    assert first["player"] == "Player"
    assert {"ac", "passive_perception", "max_hp", "initiative_bonus", "speed", "level"} <= set(
        first
    )
    assert first["current_hp"] is None


@pytest.mark.story(S_SEE)
def test_characters_by_ids_come_from_the_slip_queryset(
    club, other_club, player, session, request_for
):
    mine = _char(club, player, "Mine")
    other_owner = Membership.objects.create(user=player, club=other_club)
    foreign = Character.objects.create(club=other_club, owner=other_owner, name="Foreign")
    got = roster.roster_characters(request_for(), session, ids=[mine.pk, foreign.pk])
    assert got == [mine]


@pytest.mark.story(S_SEE)
def test_saved_characters_join_the_roster(club, player, session, request_for, member):
    char = _char(club, player, "Aria")
    assert roster.roster_characters(request_for(), session) == []
    roster.save_field(session, f"c{char.pk}", "notes", "hi", member, {char.pk})
    assert roster.roster_characters(request_for(), session) == [char]


def _row(key, roll, bonus, name, guest=False):
    return {
        "key": key,
        "guest": guest,
        "initiative_roll": roll,
        "initiative_bonus": bonus,
        "name": name,
    }


@pytest.mark.story(S_TRACK)
def test_sort_by_initiative():
    rows = [
        _row("g1", None, None, "", guest=True),
        _row("c1", None, 1, "Zed"),
        _row("c2", 12, 1, "Bo"),
        _row("c3", 15, 0, "Cy"),
        _row("c4", 12, 3, "Di"),
        _row("c5", None, 2, "Al"),
    ]
    assert [r["key"] for r in roster.sort_by_initiative(rows)] == [
        "c3",
        "c4",
        "c2",
        "c5",
        "c1",
        "g1",
    ]


@pytest.mark.story(S_TRACK)
def test_save_each_field(club, player, session, member):
    char = _char(club, player, "Aria")
    key, ids = f"c{char.pk}", {char.pk}
    assert roster.save_field(session, key, "initiative", "14", member, ids) == 14
    roster.save_field(session, key, "current_hp", "7", member, ids)
    roster.save_field(session, key, "conditions", ["prone", "blinded"], member, ids)
    roster.save_field(session, key, "notes", " held ", member, ids)
    row = RosterRow.objects.get(session=session, character=char)
    assert (row.initiative_roll, row.current_hp, row.notes) == (14, 7, "held")
    assert row.conditions == ["blinded", "prone"]
    assert row.updated_by == member
    roster.save_field(session, key, "initiative", "", member, ids)
    row.refresh_from_db()
    assert row.initiative_roll is None
    assert row.current_hp == 7


@pytest.mark.story(S_TRACK)
@pytest.mark.parametrize(
    ("field", "raw"),
    [
        ("initiative", "100"),
        ("initiative", "x"),
        ("current_hp", "-1"),
        ("current_hp", "10000"),
        ("conditions", ["nope"]),
        ("notes", "x" * 201),
        ("label", "Orc"),
        ("size", "1"),
    ],
)
def test_bad_input_is_refused(club, player, session, member, field, raw):
    char = _char(club, player, "Aria")
    with pytest.raises(ValidationError):
        roster.save_field(session, f"c{char.pk}", field, raw, member, {char.pk})
    assert not RosterRow.objects.exists()


@pytest.mark.story(S_TRACK)
def test_character_outside_allowed_ids_or_club_is_refused(
    club, other_club, player, session, member
):
    char = _char(club, player, "Aria")
    with pytest.raises(ValidationError):
        roster.save_field(session, f"c{char.pk}", "notes", "x", member, set())
    owner = Membership.objects.create(user=player, club=other_club)
    foreign = Character.objects.create(club=other_club, owner=owner, name="F")
    with pytest.raises(ValidationError):
        roster.save_field(session, f"c{foreign.pk}", "notes", "x", member, {foreign.pk})
    with pytest.raises(ValidationError):
        roster.change_hp(session, f"c{foreign.pk}", -1, 10, member, {foreign.pk})
    for key in ("g5", "g0", "zz", "c", ""):
        with pytest.raises(ValidationError):
            roster.save_field(session, key, "notes", "x", member, {char.pk})
    assert not RosterRow.objects.exists()


@pytest.mark.story(S_TRACK)
def test_guest_label_and_hp(session, member):
    roster.save_field(session, "g2", "label", "Goblin", member, set())
    assert roster.change_hp(session, "g2", 5, None, member, set()) == 5
    assert roster.change_hp(session, "g2", -9, None, member, set()) == 0


@pytest.mark.story(S_TRACK)
def test_change_hp_starts_at_max_and_floors_at_zero(club, player, session, member):
    char = _char(club, player, "Aria")
    key, ids = f"c{char.pk}", {char.pk}
    assert roster.change_hp(session, key, -3, 20, member, ids) == 17
    assert roster.change_hp(session, key, 1, 20, member, ids) == 18
    assert roster.change_hp(session, key, -99, 20, member, ids) == 0
    with pytest.raises(ValidationError):
        roster.change_hp(session, key, "x", 20, member, ids)


@pytest.mark.story(S_TRACK)
def test_sessions_and_table_keys_stay_apart(club, player, session, member):
    other = PlaySession.objects.create(club=club, title="B", starts_at=timezone.now())
    char = _char(club, player, "Aria")
    key, ids = f"c{char.pk}", {char.pk}
    roster.save_field(session, key, "notes", "a", member, ids)
    roster.save_field(session, key, "notes", "b", member, ids, table_key=7)
    roster.save_field(other, key, "notes", "c", member, ids)
    roster.clear(session)
    notes = {(r.session_id, r.table_key): r.notes for r in RosterRow.objects.all()}
    assert notes == {(session.pk, 0): "", (session.pk, 7): "b", (other.pk, 0): "c"}


@pytest.mark.story(S_TRACK)
def test_clear_blanks_values_and_keeps_rows(club, player, session, member):
    char = _char(club, player, "Aria")
    key, ids = f"c{char.pk}", {char.pk}
    roster.save_field(session, key, "initiative", "9", member, ids)
    roster.save_field(session, key, "conditions", ["prone"], member, ids)
    roster.save_field(session, "g1", "label", "Orc", member, ids)
    roster.change_hp(session, key, -1, 10, member, ids)
    roster.clear(session)
    assert RosterRow.objects.count() == 2
    for row in RosterRow.objects.all():
        assert (row.initiative_roll, row.current_hp, row.conditions, row.notes, row.label) == (
            None,
            None,
            [],
            "",
            "",
        )


@pytest.mark.story(S_TRACK)
def test_saving_never_changes_the_character_or_play_copy(club, player, session, member):
    char = _char(club, player, "Aria")
    copy = PlayCopy.objects.create(character=char, snapshot={"a": 1}, state={"hp": 3})
    before = (Character.objects.filter(pk=char.pk).values().get(), copy.state, copy.conditions)
    key, ids = f"c{char.pk}", {char.pk}
    roster.save_field(session, key, "conditions", ["prone"], member, ids)
    roster.change_hp(session, key, -2, 10, member, ids)
    roster.clear(session)
    copy.refresh_from_db()
    after = (Character.objects.filter(pk=char.pk).values().get(), copy.state, copy.conditions)
    assert after == before


@pytest.mark.story(S_TRACK)
def test_constraints(club, player, session):
    char = _char(club, player, "Aria")
    RosterRow.objects.create(session=session, character=char)
    with pytest.raises(IntegrityError), transaction.atomic():
        RosterRow.objects.create(session=session, character=char)
    with pytest.raises(IntegrityError), transaction.atomic():
        RosterRow.objects.create(session=session)
    with pytest.raises(IntegrityError), transaction.atomic():
        RosterRow.objects.create(session=session, character=char, guest_slot=1)
    RosterRow.objects.create(session=session, guest_slot=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        RosterRow.objects.create(session=session, guest_slot=1)


@pytest.mark.story("U1061")
def test_empty_table_falls_back_to_likely_characters_not_seated_elsewhere(club, rf, game_master):
    from play_sessions.models import AttendanceHint, PlaySession, SessionAttendance, SessionTable
    from player_characters.models import Character

    session = PlaySession.objects.create(club=club, title="N", starts_at=timezone.now())
    owner = Membership.objects.get(user=game_master, club=club)
    t1 = SessionTable.objects.create(session=session)
    t2 = SessionTable.objects.create(session=session)
    seated = Character.objects.create(club=club, owner=owner, name="Seated")
    free = Character.objects.create(club=club, owner=owner, name="Free")
    SessionAttendance.objects.create(session=session, character=seated, played=True, table=t1)
    AttendanceHint.objects.create(session=session, character=free)
    AttendanceHint.objects.create(session=session, character=seated)
    request = rf.get("/")
    request.user = game_master
    request.club = club
    request.membership = owner
    assert {c.name for c in roster.roster_characters(request, session, table=t2)} == {"Free"}


from character_build.tests import test_panel_speed  # noqa: E402

speedy = test_panel_speed.speedy


@pytest.mark.story("U1374")
def test_roster_row_shows_worked_speed(speedy, session, request_for, memo):
    assert roster.roster_rows(request_for(), session, [speedy])[0]["speed"] == 40


@pytest.mark.story("U1374")
def test_roster_row_without_species_has_no_speed(character, session, request_for, memo):
    assert roster.roster_rows(request_for(), session, [character])[0]["speed"] is None
