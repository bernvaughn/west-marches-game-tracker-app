"""The wrap-up page works for one table at a time."""

from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Membership
from ledger.models import LedgerEntry
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.tables import default_table
from player_characters.models import Character
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U993")]
User = get_user_model()


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


def _member(club, email, name, **flags):
    user = User.objects.create_user(email, password="pw", display_name=name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


def _seat(club, session, table, user, name):
    m = Membership.objects.get(user=user, club=club)
    PlayerRSVP.objects.get_or_create(session=session, member=m, defaults={"answer": "yes"})
    char = Character.objects.create(club=club, owner=m, name=name)
    SessionAttendance.objects.create(session=session, character=char, played=True, table=table)
    return char


@pytest.fixture
def gm_b(club):
    return _member(club, "gmb@example.com", "GM B", is_game_master=True)


@pytest.fixture
def two(club, session, game_master, gm_b, player, other_player):
    """Table A (game_master, Aria) and table B (gm_b, Bram)."""
    ta = SessionTable.objects.create(session=session, name="Crypt", gm=game_master)
    tb = SessionTable.objects.create(session=session, name="Tower", gm=gm_b)
    a = _seat(club, session, ta, player, "Aria")
    b = _seat(club, session, tb, other_player, "Bram")
    return ta, tb, a, b


def url(club, session, table=None):
    base = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    return f"{base}?table={table.pk}" if table else base


def undo_url(club, session):
    return reverse("play_sessions:wrapup_undo", args=[club.slug, session.pk])


def post_data(table, chars, tok, **extra):
    data = {"once_token": tok, "table": str(table.pk), "recap": "We won."}
    for c in chars:
        data[f"c{c.pk}-played"] = "on"
        data[f"items_{c.pk}-TOTAL_FORMS"] = "0"
        data[f"items_{c.pk}-INITIAL_FORMS"] = "0"
        data[f"items_{c.pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{c.pk}-MAX_NUM_FORMS"] = "20"
    data.update(extra)
    return data


def test_two_gms_wrap_up_their_own_tables(login, club, session, two, game_master, gm_b):
    ta, tb, a, b = two
    resp = login(game_master).post(
        url(club, session, ta), post_data(ta, [a], "t1", **{f"c{a.pk}-xp": "50"})
    )
    assert resp.status_code == 302
    page = login(gm_b).get(url(club, session, tb))
    assert page.status_code == 200
    assert b"already wrapped up" not in page.content
    assert page.context["form"] is not None
    resp = login(gm_b).post(
        url(club, session, tb), post_data(tb, [b], "t2", **{f"c{b.pk}-xp": "70"})
    )
    assert resp.status_code == 302
    assert SessionWrapup.objects.filter(session=session, undone_at__isnull=True).count() == 2


def test_undo_takes_back_only_own_table(login, club, session, two, game_master, gm_b):
    ta, tb, a, b = two
    login(game_master).post(
        url(club, session, ta), post_data(ta, [a], "t1", **{f"c{a.pk}-xp": "50"})
    )
    login(gm_b).post(url(club, session, tb), post_data(tb, [b], "t2", **{f"c{b.pk}-xp": "70"}))
    resp = login(game_master).post(
        undo_url(club, session), {"once_token": "u1", "table": str(ta.pk)}
    )
    assert resp.status_code == 302
    a.refresh_from_db()
    b.refresh_from_db()
    assert not a.xp
    assert b.xp == 70
    assert SessionWrapup.objects.get(table=ta).undone_at is not None
    assert SessionWrapup.objects.get(table=tb).undone_at is None


def test_page_lists_only_the_tables_characters(login, club, session, two, game_master):
    ta, tb, a, b = two
    page = login(game_master).get(url(club, session, ta))
    html = strip_tokens(page.content.decode())
    assert f'name="c{a.pk}-xp"' in html
    assert f'name="c{b.pk}-xp"' not in html
    assert "Bram" not in html


def test_save_bar_hidden_table_and_draft_key(login, club, session, two, game_master):
    ta = two[0]
    html = login(game_master).get(url(club, session, ta)).content.decode()
    assert "wm-save-bar" in html
    assert f'<input type="hidden" name="table" value="{ta.pk}">' in html
    assert f'data-wm-draft-key="wrapup:{ta.pk}:{game_master.pk}"' in html


@pytest.fixture
def guest_setup(club, session, player, other_player):
    guest = _member(club, "guest@example.com", "Guest")
    table = SessionTable.objects.create(session=session, name="Guest", gm=guest, gm_is_guest=True)
    char = _seat(club, session, table, other_player, "Bram")
    return guest, table, char


def test_guest_save_makes_pending_update_only(login, club, session, guest_setup):
    guest, table, char = guest_setup
    client = login(guest)
    data = post_data(table, [char], "g1", **{f"c{char.pk}-xp": "40"})
    assert client.post(url(club, session, table), data).status_code == 302
    update = TableUpdate.objects.get(table=table)
    assert update.source == TableUpdate.Source.GUEST
    assert update.status == TableUpdate.Status.PENDING
    assert update.payload["played"] == [char.pk]
    assert update.payload["characters"][0]["xp"] == 40
    assert not SessionWrapup.objects.exists()
    assert not LedgerEntry.objects.exists()
    char.refresh_from_db()
    assert not char.xp
    page = client.get(url(club, session, table))
    assert "Waiting for" in page.content.decode()
    client.post(url(club, session, table), post_data(table, [char], "g2"))
    assert TableUpdate.objects.filter(table=table).count() == 1


def test_guest_page_folds_each_character(login, club, session, guest_setup):
    guest, table, char = guest_setup
    html = login(guest).get(url(club, session, table)).content.decode()
    assert "data-wrapup-fold" in html
    assert "Add another item" in html
    assert f'name="c{char.pk}-xp"' in html


def test_guest_cannot_reward_own_character(login, club, session, guest_setup):
    guest, table, _ = guest_setup
    own = _seat(club, session, table, guest, "Gwen")
    resp = login(guest).post(
        url(club, session, table), post_data(table, [own], "g1", **{f"c{own.pk}-xp": "40"})
    )
    assert resp.status_code == 200
    assert not TableUpdate.objects.exists()


def test_other_gm_sees_a_named_table_read_only(login, club, session, two, gm_b):
    ta, tb, a, b = two
    client = login(gm_b)
    page = client.get(url(club, session, ta))
    html = strip_tokens(page.content.decode())
    assert page.status_code == 200
    assert f"c{a.pk}-" not in html
    assert "Undo" not in html
    assert "Aria" in html
    assert client.post(url(club, session, ta), post_data(ta, [a], "x1")).status_code == 403
    resp = client.post(undo_url(club, session), {"once_token": "x2", "table": str(ta.pk)})
    assert resp.status_code == 403


def test_table_choice_without_query(login, club, session, two, game_master, club_admin, player):
    ta = two[0]
    page = login(game_master).get(url(club, session))
    assert page.context["table"] == ta
    page = login(club_admin).get(url(club, session))
    assert page.context["table"] == default_table(session)
    assert login(player).get(url(club, session)).status_code == 403


def test_table_of_another_session_is_404(login, club, session, two, game_master):
    other = PlaySession.objects.create(
        club=club,
        title="Other",
        starts_at=datetime(2024, 7, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 7, 1, 22, 0, tzinfo=UTC),
    )
    foreign = SessionTable.objects.create(session=other, name="Elsewhere")
    assert login(game_master).get(url(club, session, foreign)).status_code == 404


def _wrap_a(login, club, session, two, game_master, **extra):
    ta, tb, a, b = two
    client = login(game_master)
    resp = client.post(url(club, session, ta), post_data(ta, [a], "t1", **extra), follow=True)
    return resp


def test_summary_says_one_downtime_point_and_converts_coins(login, club, session, two, game_master):
    a = two[2]
    resp = _wrap_a(
        login,
        club,
        session,
        two,
        game_master,
        **{f"c{a.pk}-points": "1", f"c{a.pk}-coins_gp": "10"},
    )
    html = resp.content.decode()
    assert "1 downtime point" in html
    assert "1 downtime points" not in html
    assert "10 <abbr" in html or "10 gp" in html
    assert " cp" not in html.split("Wrapped up", 1)[1].split("Back to the session", 1)[0]


def test_message_names_the_table_when_several(login, club, session, two, game_master):
    resp = _wrap_a(login, club, session, two, game_master)
    msgs = [str(m) for m in resp.context["messages"]]
    assert "Crypt wrapped up." in msgs


def test_message_for_one_table_is_unchanged(login, club, session, game_master, player):
    ta = default_table(session)
    a = _seat(club, session, ta, player, "Aria")
    resp = login(game_master).post(url(club, session, ta), post_data(ta, [a], "t1"), follow=True)
    assert "Session wrapped up." in [str(m) for m in resp.context["messages"]]


@pytest.mark.story("U1516")
def test_guest_form_says_own_character_is_not_rewarded(
    login, club, session, guest_setup, game_master
):
    guest, table, _ = guest_setup
    sentence = "Your own character is not rewarded at a table you run as a guest."
    assert sentence in login(guest).get(url(club, session, table)).content.decode()
    other = default_table(session)
    assert sentence not in login(game_master).get(url(club, session, other)).content.decode()
