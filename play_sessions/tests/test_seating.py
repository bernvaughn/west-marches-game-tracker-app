"""The seating screen: every character of a session on one page (story U1450)."""

from datetime import timedelta

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from play_sessions import core, hooks_attendance, tables
from play_sessions.models import (
    AttendanceChange,
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.services_attendance import all_on_one_note
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1450")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


@pytest.fixture
def table_a(session, game_master):
    return SessionTable.objects.create(session=session, gm=game_master, name="Alpha")


@pytest.fixture
def table_b(session, club_admin):
    return SessionTable.objects.create(session=session, gm=club_admin, name="Beta")


def _player(club, session, email, *names):
    user = User.objects.create_user(email, password="pw", display_name=email.split("@")[0])
    member = Membership.objects.create(user=user, club=club)
    PlayerRSVP.objects.create(session=session, member=member, answer=PlayerRSVP.Answer.YES)
    return member, [Character.objects.create(name=n, club=club, owner=member) for n in names]


def _url(club, session):
    return reverse("play_sessions:seating", args=[club.slug, session.pk])


def _post(client, club, session, seats):
    data = {"came": [str(c.pk) for c, t in seats if t is not None]}
    for char, table in seats:
        data[f"table-{char.pk}"] = table.pk if table else ""
    return client.post(_url(club, session), data)


@pytest.mark.story("U2365")
def test_access(club, session, game_master, club_admin, player, login, table_a):
    assert login(player).post(_url(club, session), {"add_all": "1"}).status_code == 403
    assert login(game_master).get(_url(club, session)).status_code == 200
    assert login(club_admin).get(_url(club, session)).status_code == 200
    assert login(player).get(_url(club, session)).status_code == 403


def test_guest_gm_gets_403_but_keeps_table_page(club, session, login, table_a):
    guest = User.objects.create_user("guest@example.com", password="pw", display_name="Guest")
    Membership.objects.create(user=guest, club=club)
    own = SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True)
    client = login(guest)
    assert client.get(_url(club, session)).status_code == 403
    assert client.get(tables.table_link("attendance", own)).status_code == 200


@pytest.mark.story("U2363")
def test_one_post_seats_two_tables(club, session, game_master, login, table_a, table_b):
    _, (a, b) = _player(club, session, "p@example.com", "Aria", "Bram")
    response = _post(login(game_master), club, session, [(a, table_a), (b, table_b)])
    assert response.status_code == 302
    assert "Seating saved: 2 characters at 2 tables." in [
        str(m) for m in get_messages(response.wsgi_request)
    ]
    assert SessionAttendance.objects.get(character=a).table == table_a
    assert SessionAttendance.objects.get(character=b).table == table_b
    assert SessionAttendance.objects.filter(played=True).count() == 2


def test_move_between_tables_writes_no_history(
    club, session, game_master, login, table_a, table_b, monkeypatch
):
    _, (a,) = _player(club, session, "p@example.com", "Aria")
    client = login(game_master)
    _post(client, club, session, [(a, table_a)])
    sent = []
    core.attendance_saved.connect(lambda sender, **kw: sent.append(kw["characters"]), weak=False)
    _post(client, club, session, [(a, table_b)])
    assert SessionAttendance.objects.get(character=a).table == table_b
    assert not AttendanceChange.objects.exists()
    assert sent[-1] == []


def test_untick_marks_absent_and_writes_history(club, session, game_master, login, table_a):
    _, (a,) = _player(club, session, "p@example.com", "Aria")
    client = login(game_master)
    _post(client, club, session, [(a, table_a)])
    _post(client, club, session, [(a, None)])
    row = SessionAttendance.objects.get(character=a)
    assert row.played is False and row.table is None
    assert AttendanceChange.objects.filter(old_played=True, new_played=False).count() == 1


def test_locked_tables_are_read_only(club, session, game_master, login, table_a, table_b):
    _, (a, b, c) = _player(club, session, "p@example.com", "Aria", "Bram", "Cora")
    client = login(game_master)
    _post(client, club, session, [(a, table_a), (b, table_b)])
    SessionWrapup.objects.create(session=session, table=table_a, created_by=game_master)
    TableUpdate.objects.create(table=table_b, status=TableUpdate.Status.PENDING)
    html = client.get(_url(club, session)).content.decode()
    assert "Plays at Alpha. Wrap-up done." in html
    assert "Plays at Beta. Wrap-up sent." in html
    # Forged posts cannot move them or seat anyone at a locked table.
    _post(client, club, session, [(a, None), (b, None), (c, table_a)])
    assert SessionAttendance.objects.get(character=a).played is True
    assert SessionAttendance.objects.get(character=b).played is True
    assert not SessionAttendance.objects.filter(character=c, played=True).exists()


@pytest.mark.story("U2363")
def test_table_without_tick_counts_as_came(club, session, game_master, login, table_a):
    _, (a,) = _player(club, session, "p@example.com", "Aria")
    response = login(game_master).post(
        _url(club, session), {f"table-{a.pk}": table_a.pk}, follow=True
    )
    assert SessionAttendance.objects.get(character=a, played=True).table == table_a
    assert "Seating saved: 1 character at 1 table." in response.content.decode()


@pytest.mark.story("U2363")
def test_hidden_table_without_tick_does_not_seat_anyone(club, session, game_master, login):
    _, (a,) = _player(club, session, "p@example.com", "Aria")
    table = tables.default_table(session)
    response = login(game_master).post(
        _url(club, session), {f"table-{a.pk}": table.pk}, follow=True
    )
    assert not SessionAttendance.objects.filter(played=True).exists()
    assert "Seating saved: no one is seated." in response.content.decode()


@pytest.mark.story("U2363")
def test_tick_without_table_uses_club_table(club, session, game_master, login, table_a):
    _, (a, b) = _player(club, session, "p@example.com", "Aria", "Bram")
    response = login(game_master).post(_url(club, session), {"came": [a.pk, b.pk]}, follow=True)
    assert (
        SessionAttendance.objects.filter(played=True, table=tables.default_table(session)).count()
        == 2
    )
    assert "Aria and Bram sit at Club table" in response.content.decode()


@pytest.mark.story("U2365")
def test_tick_without_table_when_club_table_locked(
    club, session, game_master, login, table_a, table_b
):
    member, (a,) = _player(club, session, "p@example.com", "Aria")
    SessionWrapup.objects.create(
        session=session, table=tables.default_table(session), created_by=game_master
    )
    response = login(game_master).post(_url(club, session), {"came": [a.pk]})
    assert response.status_code == 302
    assert not SessionAttendance.objects.get(character=a).played
    assert member in hooks_attendance.no_shows(session)


def test_note_when_all_on_one_table(club, session, game_master, login, table_a, table_b):
    _, (a, b) = _player(club, session, "p@example.com", "Aria", "Bram")
    client = login(game_master)
    data = {"came": [a.pk, b.pk], f"table-{a.pk}": table_a.pk, f"table-{b.pk}": table_a.pk}
    response = client.post(_url(club, session), data, follow=True)
    assert (
        "Seating saved: 2 characters at 1 table. All 2 are on Alpha." in response.content.decode()
    )
    assert SessionAttendance.objects.filter(played=True).count() == 2
    assert all_on_one_note(session) == "All 2 are on Alpha."
    page = client.get(_url(club, session)).content.decode()
    assert "All 2 are on Alpha." in page


def test_no_note_cases(club, session, game_master, login, table_a, table_b):
    _, (a, b) = _player(club, session, "p@example.com", "Aria", "Bram")
    client = login(game_master)
    _post(client, club, session, [(a, table_a)])
    assert all_on_one_note(session) == ""
    _post(client, club, session, [(a, table_a), (b, table_b)])
    assert all_on_one_note(session) == ""


def test_no_note_when_only_club_table_is_empty(club, session, game_master, login, table_a):
    _, (a, b) = _player(club, session, "p@example.com", "Aria", "Bram")
    _post(login(game_master), club, session, [(a, table_a), (b, table_a)])
    assert all_on_one_note(session) == ""


@pytest.mark.story("U2365")
def test_guest_gms_own_character_cannot_sit_at_their_table(club, session, game_master, login):
    guest = User.objects.create_user("guest@example.com", password="pw", display_name="Guest")
    member = Membership.objects.create(user=guest, club=club)
    PlayerRSVP.objects.create(session=session, member=member, answer=PlayerRSVP.Answer.YES)
    mine = Character.objects.create(name="Mine", club=club, owner=member)
    own = SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True, name="Cellar")
    other = SessionTable.objects.create(session=session, gm=game_master, name="Attic")
    client = login(game_master)
    html = client.get(_url(club, session)).content.decode()
    assert f">{other.label}</option>" in html
    assert f">{own.label}</option>" not in html
    response = client.post(_url(club, session), {"switch": "table"})
    assert not response.context["form"].by_table[str(own.pk)]
    response = client.post(_url(club, session), {"layout": "table", f"at-{own.pk}": [mine.pk]})
    assert "cannot sit at Cellar" in response.content.decode()
    assert not SessionAttendance.objects.exists()
    _post(client, club, session, [(mine, own)])
    assert not SessionAttendance.objects.filter(character=mine, played=True).exists()


@pytest.mark.story("U2365")
def test_add_members_keeps_picks(club, session, game_master, login, table_a, table_b):
    _, (a,) = _player(club, session, "a@example.com", "Aria")
    members = [_player(club, session, f"p{i}@example.com", f"Hero{i}")[0] for i in range(3)]
    PlayerRSVP.objects.filter(member__in=members).delete()
    PlayerRSVP.objects.create(session=session, member=members[2], answer="maybe")
    response = login(game_master).post(
        _url(club, session),
        {
            "add": "1",
            "add_members": [m.pk for m in members],
            "came": [a.pk],
            f"table-{a.pk}": table_b.pk,
        },
        HTTP_HX_REQUEST="true",
    )
    assert response.status_code == 200
    assert "toast" in response["HX-Trigger"]
    assert 'id="seating-form"' in response.content.decode()
    assert PlayerRSVP.objects.filter(session=session, answer="yes").count() == 3
    assert PlayerRSVP.objects.get(member=members[2]).answer == "maybe"
    assert len(response.context["rows"]) == 4
    cr = response.context["form"].characters[a.pk]
    assert cr["checked"] and cr["picked"] == str(table_b.pk)
    assert not SessionAttendance.objects.exists()


def test_tables_section_link(club, session, game_master, player, login, table_a):
    page = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    assert "Seat everyone" in login(game_master).get(page).content.decode()
    assert "Seat everyone" not in login(player).get(page).content.decode()


@pytest.mark.story("U2365")
def test_seat_twelve_at_three_tables(club, session, game_master, login, table_a, table_b):
    players = [_player(club, session, f"user{i}@example.com", f"Hero{i}") for i in range(12)]
    late = [member.pk for member, _ in players[3:]]
    PlayerRSVP.objects.filter(member_id__in=late).delete()
    client = login(game_master)
    url = _url(club, session)
    response = client.post(url, {"layout": "table", "add_members": late, "add": "1"})
    assert response.status_code == 200
    assert response.content.count(b"Who played here?") == 3
    assert len(response.context["rows"]) == 12
    chars = [char.pk for _, (char,) in players]
    data = {"layout": "table"}
    for i, table in enumerate((tables.default_table(session), table_a, table_b)):
        data[f"at-{table.pk}"] = chars[4 * i : 4 * i + 4]
    response = client.post(url, data)
    assert response.status_code == 302
    assert SessionAttendance.objects.filter(played=True).count() == 12
    for table in (table_a, table_b):
        assert set(
            SessionAttendance.objects.filter(table=table).values_list("character_id", flat=True)
        ) == set(data[f"at-{table.pk}"])


@pytest.mark.story("U2365")
def test_add_all_skips_members_without_characters(
    club, session, game_master, login, table_a, player, character
):
    client = login(game_master)
    response = client.post(_url(club, session), {"add_all": "1"})
    assert response.status_code == 200
    assert PlayerRSVP.objects.get(session=session).member.user == player
    assert not response.context["form"].characters[character.pk]["checked"]


@pytest.mark.story("U2365")
def test_table_picks_survive_add_and_switch(club, session, game_master, login, table_a, table_b):
    _, (a, b) = _player(club, session, "a@example.com", "Aria", "Bea")
    member, _ = _player(club, session, "b@example.com", "Cam")
    PlayerRSVP.objects.filter(member=member).delete()
    client = login(game_master)
    url = _url(club, session)
    data = {"layout": "table", f"at-{table_a.pk}": [a.pk], f"at-{table_b.pk}": [b.pk]}
    for action in ({"add": "1", "add_members": [member.pk]}, {"switch": "player"}):
        response = client.post(url, data | action)
        assert response.context["form"].picks == {
            a.pk: (True, str(table_a.pk)),
            b.pk: (True, str(table_b.pk)),
        }
    assert response.context["layout"] == "player"
    assert not SessionAttendance.objects.exists()
    assert client.post(url, data).status_code == 302
    before = set(SessionAttendance.objects.values_list("pk", "character_id", "table_id", "played"))
    _post(client, club, session, [(a, table_a), (b, table_b)])
    assert (
        set(SessionAttendance.objects.values_list("pk", "character_id", "table_id", "played"))
        == before
    )


@pytest.mark.story("U2365")
def test_two_tables_rejected(club, session, game_master, login, table_a, table_b):
    _, (a,) = _player(club, session, "a@example.com", "Aria")
    response = login(game_master).post(
        _url(club, session),
        {
            "layout": "table",
            f"at-{table_a.pk}": [a.pk],
            f"at-{table_b.pk}": [a.pk],
        },
    )
    assert "Aria is ticked at two tables." in response.content.decode()
    assert not SessionAttendance.objects.exists()
