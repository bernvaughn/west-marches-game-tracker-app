"""Attendance per table: big rows, Mark everyone, seats at other tables."""

import re
from datetime import timedelta
from html.parser import HTMLParser

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from downtime.models import DowntimePointEntry
from play_sessions import tables
from play_sessions.models import (
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
)
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1000")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() - timedelta(hours=3)
    )


def _user(email, name):
    return User.objects.create_user(email, password="pw", display_name=name)


@pytest.fixture
def gm2(club):
    user = _user("gm2@example.com", "Second GM")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


def _player(club, session, email, *names, answer=PlayerRSVP.Answer.YES):
    member = Membership.objects.create(user=_user(email, email.split("@")[0]), club=club)
    PlayerRSVP.objects.create(session=session, member=member, answer=answer)
    chars = [Character.objects.create(name=n, club=club, owner=member) for n in names]
    return member, chars


def _url(club, session, table=None):
    url = reverse("play_sessions:attendance", args=[club.slug, session.pk])
    return f"{url}?table={table.pk}" if table else url


def _ticked(response):
    html = response.content.decode()
    return set(re.findall(r'value="(\d+)"\s+checked', html))


def test_each_box_sits_inside_a_label(club, session, game_master, login):
    _, (char,) = _player(club, session, "a@example.com", "Aria")
    html = login(game_master).get(_url(club, session)).content.decode()
    label = re.search(r'<label class="wm-attendance-tap">(.*?)</label>', html, re.S)
    assert label and f'value="{char.pk}"' in label.group(1)


def test_save_seats_ticked_characters_at_the_named_table(club, session, gm2, login):
    table = SessionTable.objects.create(session=session, gm=gm2)
    member, (a, b) = _player(club, session, "a@example.com", "Aria", "Bram")
    response = login(gm2).post(
        _url(club, session, table), {"table": table.pk, f"members-{member.pk}": a.pk}
    )
    assert response.status_code == 302
    row = SessionAttendance.objects.get(session=session, character=a)
    assert row.table == table and row.played
    assert not SessionAttendance.objects.filter(character=b, played=True).exists()


def test_character_at_another_table_shows_gm_and_has_no_box(club, session, gm2, login):
    table = SessionTable.objects.create(session=session, gm=gm2)
    member, (a,) = _player(club, session, "a@example.com", "Aria")
    SessionAttendance.objects.create(
        session=session, character=a, played=True, table=tables.default_table(session)
    )
    html = login(gm2).get(_url(club, session, table)).content.decode()
    assert "Plays at the club table" in html
    assert f'name="members-{member.pk}"' not in html
    login(gm2).post(_url(club, session, table), {"table": table.pk, f"members-{member.pk}": a.pk})
    assert SessionAttendance.objects.get(character=a).table == tables.default_table(session)


def test_character_seated_elsewhere_names_that_gm(club, session, game_master, gm2, login):
    table = SessionTable.objects.create(session=session, gm=gm2)
    _, (a,) = _player(club, session, "a@example.com", "Aria")
    SessionAttendance.objects.create(session=session, character=a, played=True, table=table)
    html = login(game_master).get(_url(club, session)).content.decode()
    assert "Plays at Second GM" in html


def test_seat_taken_race_shows_error_and_saves_nothing(club, session, game_master, gm2, login):
    table = SessionTable.objects.create(session=session, gm=gm2)
    member, (a, b) = _player(club, session, "a@example.com", "Aria", "Bram")
    SessionAttendance.objects.create(session=session, character=a, played=True, table=table)
    response = login(game_master).post(
        _url(club, session),
        {"table": tables.default_table(session).pk, f"members-{member.pk}": [a.pk, b.pk]},
    )
    assert response.status_code == 200
    assert not SessionAttendance.objects.filter(character=b).exists()
    assert SessionAttendance.objects.get(character=a).table == table


def test_mark_all_ticks_the_right_boxes_and_saves_nothing(club, session, game_master, login):
    _player(club, session, "a@example.com", "Solo")
    _, (h1, h2) = _player(club, session, "b@example.com", "Hinted", "Other")
    _player(club, session, "c@example.com", "Many1", "Many2")
    AttendanceHint.objects.create(session=session, character=h1)
    response = login(game_master).post(_url(club, session), {"mark_all": "1"})
    assert response.status_code == 200
    assert str(h1.pk) in _ticked(response)
    assert len(_ticked(response)) == 2
    assert response.content.decode().count("No character named") == 1
    assert not SessionAttendance.objects.exists()


def test_guest_gm_runs_only_their_own_table(club, session, game_master, login):
    guest = _user("guest@example.com", "Guest")
    Membership.objects.create(user=guest, club=club)
    own = SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True)
    other = SessionTable.objects.create(session=session, gm=game_master)
    pm, (a,) = _player(club, session, "a@example.com", "Aria")
    guest_member = Membership.objects.get(user=guest)
    mine = Character.objects.create(name="Mine", club=club, owner=guest_member)
    PlayerRSVP.objects.create(session=session, member=guest_member, answer="yes")
    client = login(guest)
    response = client.get(_url(club, session, own))
    assert response.status_code == 200
    assert f'value="{mine.pk}"' not in response.content.decode()
    assert "You run this table" in response.content.decode()
    assert client.get(_url(club, session, other)).status_code == 403
    assert client.get(_url(club, session, tables.default_table(session))).status_code == 403
    assert (
        client.post(_url(club, session, own), {"table": own.pk, "add_member": 1}).status_code == 403
    )
    client.post(
        _url(club, session, own),
        {"table": own.pk, f"members-{pm.pk}": a.pk, f"members-{guest_member.pk}": mine.pk},
    )
    assert SessionAttendance.objects.get(character=a).table == own
    assert not SessionAttendance.objects.filter(character=mine, played=True).exists()


def test_other_gm_is_refused_and_old_url_saves_to_default_table(
    club, session, game_master, gm2, login
):
    named = SessionTable.objects.create(session=session, gm=game_master)
    member, (a,) = _player(club, session, "a@example.com", "Aria")
    assert login(gm2).get(_url(club, session, named)).status_code == 403
    login(game_master)
    default = tables.default_table(session)
    SessionTable.objects.filter(pk=named.pk).delete()
    response = login(game_master).post(_url(club, session), {f"members-{member.pk}": a.pk})
    assert response.status_code == 302
    assert SessionAttendance.objects.get(character=a).table in (default, None)


class _FormNesting(HTMLParser):
    """Count form start tags seen while another form is open, and the Save button's form."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.nested = 0
        self.save_inside = False
        self.controls = set()

    def handle_starttag(self, tag, attrs):
        if tag == "form":
            if self.stack:
                self.nested += 1
            self.stack.append(dict(attrs).get("id"))
        elif tag in ("select", "button") and "attendance-form" in self.stack:
            self.controls.add(dict(attrs).get("name"))

    def handle_endtag(self, tag):
        if tag == "form" and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if "Save attendance" in data and "attendance-form" in self.stack:
            self.save_inside = True


@pytest.mark.story("U1062")
@pytest.mark.parametrize("extra_table", [False, True])
@pytest.mark.parametrize("hinted", [False, True])
def test_no_form_inside_the_attendance_form(club, session, game_master, login, extra_table, hinted):
    _, (a, _b) = _player(club, session, "a@example.com", "Aria", "Bram")
    _player(club, session, "b@example.com", "Cass")
    table = None
    if extra_table:
        table = SessionTable.objects.create(session=session, gm=game_master)
    if hinted:
        AttendanceHint.objects.create(session=session, character=a)
    html = login(game_master).get(_url(club, session, table)).content.decode()
    assert "Bring" in html
    parser = _FormNesting()
    parser.feed(html)
    assert parser.nested == 0
    assert parser.save_inside
    assert {"add_member", "add"} <= parser.controls


def _info(response):
    return [str(m) for m in response.context["messages"]]


def test_mark_all_message_singular(club, session, game_master, login):
    _, (h1,) = _player(club, session, "b@example.com", "Hinted")
    _, (m1, m2) = _player(club, session, "c@example.com", "Many1", "Many2")
    AttendanceHint.objects.create(session=session, character=h1)
    response = login(game_master).post(_url(club, session), {"mark_all": "1"})
    assert _info(response)[0].startswith(
        "Ticked 1 character. 1 player named no character: pick theirs below."
    )


def test_mark_all_message_plural(club, session, game_master, login):
    for email, name in (("a@example.com", "A"), ("b@example.com", "B")):
        _, (c,) = _player(club, session, email, name)
        AttendanceHint.objects.create(session=session, character=c)
    for email, a, b in (("c@example.com", "C1", "C2"), ("d@example.com", "D1", "D2")):
        _player(club, session, email, a, b)
    response = login(game_master).post(_url(club, session), {"mark_all": "1"})
    assert _info(response)[0].startswith(
        "Ticked 2 characters. 2 players named no character: pick theirs below."
    )


@pytest.fixture(params=["default", "named"])
def table_for(request, session, gm2):
    if request.param == "default":
        return None
    return SessionTable.objects.create(session=session, gm=gm2)


@pytest.mark.story("U1071")
def test_mark_all_ticks_six_single_character_players(club, session, gm2, login, table_for):
    pks = set()
    for i in range(6):
        _, (c,) = _player(club, session, f"p{i}@example.com", f"Hero{i}")
        pks.add(str(c.pk))
    response = login(gm2).post(_url(club, session, table_for), {"mark_all": "1"})
    assert _ticked(response) == pks
    assert "Ticked 6 characters." in response.content.decode()
    assert not SessionAttendance.objects.exists()


@pytest.mark.story("U1071")
def test_mark_all_skips_two_characters_and_other_table(club, session, game_master, gm2, login):
    other = SessionTable.objects.create(session=session, gm=gm2)
    _player(club, session, "a@example.com", "Many1", "Many2")
    _, (away,) = _player(club, session, "b@example.com", "Away")
    SessionAttendance.objects.create(session=session, character=away, played=True, table=other)
    response = login(game_master).post(_url(club, session), {"mark_all": "1"})
    assert _ticked(response) == set()
    assert response.content.decode().count("No character named") == 1


@pytest.mark.story("U1071")
def test_mark_all_ticks_the_living_character(club, session, game_master, login):
    _, (alive, dead) = _player(club, session, "a@example.com", "Alive", "Dead")
    dead.died_on = timezone.now().date()
    dead.save()
    response = login(game_master).post(_url(club, session), {"mark_all": "1"})
    assert _ticked(response) == {str(alive.pk)}


@pytest.mark.story("U1071")
def test_empty_save_asks_then_confirm_saves(club, session, gm2, login, table_for):
    _, (c,) = _player(club, session, "a@example.com", "Solo")
    client = login(gm2)
    url = _url(club, session, table_for)
    response = client.post(url, {})
    assert response.status_code == 200
    assert "Nobody is ticked. Save as nobody played?" in response.content.decode()
    assert not SessionAttendance.objects.exists()
    response = client.post(url, {"confirm_empty": "1"})
    assert response.status_code == 302
    assert SessionAttendance.objects.filter(character=c, played=False).exists()


@pytest.mark.story("U1071")
def test_clearing_saved_players_does_not_ask(club, session, game_master, login):
    member, (c,) = _player(club, session, "a@example.com", "Solo")
    client = login(game_master)
    url = _url(club, session)
    assert client.post(url, {f"members-{member.pk}": [c.pk]}).status_code == 302
    assert client.post(url, {}).status_code == 302


@pytest.mark.story("U2515")
def test_add_keeps_ticks_and_unticks_on_refresh(club, session, game_master, login):
    session.starts_at = timezone.now() + timedelta(hours=1)
    session.save()
    member, (a, b) = _player(club, session, "a@example.com", "Aria", "Bram")
    _, (c,) = _player(club, session, "c@example.com", "Cass")
    AttendanceHint.objects.create(session=session, character=c)
    walk_in = Membership.objects.create(club=club, user=_user("d@example.com", "Dee"))
    Character.objects.create(club=club, owner=walk_in, name="Dawn")
    client = login(game_master)
    url = _url(club, session)
    assert _ticked(client.get(url)) == {str(c.pk)}
    data = {"add": "1", "add_member": walk_in.pk, f"members-{member.pk}": [a.pk, b.pk]}
    for _ in range(2):
        response = client.post(url, data, follow=True)
        assert _ticked(response) == {str(a.pk), str(b.pk)}
        assert "Dawn played" in response.content.decode()
        assert not SessionAttendance.objects.exists()
        assert PlayerRSVP.objects.get(session=session, member=walk_in).points_paid_at
        assert DowntimePointEntry.objects.filter(character__owner=walk_in).count() == 1


@pytest.mark.story("U2515")
@pytest.mark.parametrize("duplicate", [True, False])
def test_failed_add_keeps_mark_all_ticks(club, session, game_master, login, duplicate):
    member, (a,) = _player(club, session, "a@example.com", "Aria")
    client = login(game_master)
    url = _url(club, session)
    marked = client.post(url, {"mark_all": "1"})
    assert _ticked(marked) == {str(a.pk)}
    response = client.post(
        url,
        {"add": "1", "add_member": member.pk if duplicate else "bad", f"members-{member.pk}": a.pk},
        follow=True,
    )
    assert _ticked(response) == _ticked(marked)
    assert not SessionAttendance.objects.exists()


@pytest.mark.story("U2515")
def test_add_rechecks_other_seats_and_guest_gm(club, session, club_admin, login):
    guest, (own,) = _player(club, session, "guest@example.com", "Mine")
    table = SessionTable.objects.create(session=session, gm=guest.user, gm_is_guest=True)
    member, (here, away) = _player(club, session, "a@example.com", "Aria", "Bram")
    SessionAttendance.objects.create(
        session=session, character=away, played=True, table=tables.default_table(session)
    )
    walk_in = Membership.objects.create(club=club, user=_user("d@example.com", "Dee"))
    response = login(club_admin).post(
        _url(club, session, table),
        {
            "add": "1",
            "add_member": walk_in.pk,
            f"members-{guest.pk}": own.pk,
            f"members-{member.pk}": [here.pk, away.pk],
        },
    )
    assert _ticked(response) == {str(here.pk)}
    assert SessionAttendance.objects.get().character == away


@pytest.mark.story("U2515")
def test_save_with_member_selected_only_saves_attendance(club, session, game_master, login):
    member, (a,) = _player(club, session, "a@example.com", "Aria")
    walk_in = Membership.objects.create(club=club, user=_user("d@example.com", "Dee"))
    response = login(game_master).post(
        _url(club, session),
        {"save": "1", "add_member": walk_in.pk, f"members-{member.pk}": a.pk},
    )
    assert response.status_code == 302
    assert SessionAttendance.objects.get(character=a).played
    assert not PlayerRSVP.objects.filter(member=walk_in).exists()


@pytest.mark.story("U2515")
def test_empty_choice_shows_choose_a_member_first(club, session, game_master, login):
    member, (a,) = _player(club, session, "a@example.com", "Aria")
    client = login(game_master)
    url = _url(club, session)
    # Pre-tick the character
    response = client.post(url, {"mark_all": "1"})
    assert _ticked(response) == {str(a.pk)}
    # Try to add with empty member choice
    response = client.post(
        url, {"add": "1", "add_member": "", f"members-{member.pk}": a.pk}, follow=True
    )
    assert response.status_code == 200
    assert "Choose a member first." in response.content.decode()
    # Ticks preserved
    assert _ticked(response) == {str(a.pk)}
    # RSVP unchanged
    rsvp = PlayerRSVP.objects.get(session=session, member=member)
    assert rsvp.answer == PlayerRSVP.Answer.YES
    # No SessionAttendance rows created
    assert not SessionAttendance.objects.filter(session=session).exists()


@pytest.mark.story("U2515")
def test_other_club_member_shows_not_in_this_club(club, session, game_master, login):
    """A member from another club cannot be added; ticks and RSVP are preserved."""
    other_club = club.__class__.objects.create(name="Other Club", slug="other")
    other_user = _user("other@example.com", "Other")
    other_member = Membership.objects.create(user=other_user, club=other_club)
    member, (a,) = _player(club, session, "a@example.com", "Aria")
    client = login(game_master)
    url = _url(club, session)
    # Pre-tick the character
    response = client.post(url, {"mark_all": "1"})
    assert _ticked(response) == {str(a.pk)}
    # Try to add the other-club member
    response = client.post(
        url, {"add": "1", "add_member": other_member.pk, f"members-{member.pk}": a.pk}, follow=True
    )
    assert response.status_code == 200
    assert "That member is not in this club." in response.content.decode()
    # Ticks preserved
    assert _ticked(response) == {str(a.pk)}
    # RSVP unchanged
    rsvp = PlayerRSVP.objects.get(session=session, member=member)
    assert rsvp.answer == PlayerRSVP.Answer.YES
    # No SessionAttendance rows created
    assert not SessionAttendance.objects.filter(session=session).exists()
