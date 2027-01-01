# ruff: noqa: F811
"""The saved wrap-up offers the next table, and the parcel pickers share one block."""

import pytest
from django.urls import reverse

from ledger.models import LootParcel
from play_sessions.models import SessionTable, TableUpdate
from play_sessions.table_access import next_table
from play_sessions.tables import default_table
from play_sessions.tests.test_wrapup_view_tables import (  # noqa: F401
    _member,
    _seat,
    gm_b,
    post_data,
    session,
    two,
    url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2466")]


def _save(login, club, session, user, table, chars):
    return login(user).post(url(club, session, table), post_data(table, chars, "t1"), follow=True)


def _tail(resp):
    return resp.content.decode().split("Wrapped up</h2>", 1)[1]


def test_draft_table_is_offered(login, club, session, two, club_admin):
    ta, tb, a, _ = two
    html = _tail(_save(login, club, session, club_admin, ta, [a]))
    assert "Wrap up Tower" in html
    assert f"?table={tb.pk}" in html
    assert html.index("Wrap up Tower") < html.index("Back to the session")
    assert "All tables are wrapped up" not in html


def test_waiting_table_is_offered_for_review(login, club, session, two, club_admin):
    ta, tb, a, b = two
    update = TableUpdate.objects.create(
        table=tb,
        source=TableUpdate.Source.AGENT,
        payload={"played": [b.pk], "characters": [], "recap": "x"},
    )
    html = _tail(_save(login, club, session, club_admin, ta, [a]))
    assert "Review Tower" in html
    assert reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk]) in html


def test_guest_gm_gets_no_table_they_cannot_run(club, session, two, player):
    ta, tb, a, b = two
    guest = _member(club, "guest@example.com", "Guest")
    table = SessionTable.objects.create(session=session, name="Guest", gm=guest, gm_is_guest=True)
    TableUpdate.objects.create(table=tb, payload={"played": [b.pk]})
    assert next_table(guest, session, table) is None


def test_gm_gets_no_table_of_another_gm(club, session, two, game_master):
    assert next_table(game_master, session, two[0]) is None


def test_last_table_says_all_wrapped_up(login, club, session, two, game_master, gm_b):
    ta, tb, a, b = two
    _save(login, club, session, gm_b, tb, [b])
    html = _tail(_save(login, club, session, game_master, ta, [a]))
    assert "All tables are wrapped up." in html
    assert "Wrap up Tower" not in html


def test_parcel_pickers_share_one_block(login, club, session, two, game_master):
    LootParcel.objects.create(club=club, name="Hoard", kind="shared")
    html = login(game_master).get(url(club, session, two[0])).content.decode()
    block = html.split("data-loot-parcels", 1)[1].split("</section>", 1)[0]
    assert "Same for everyone" in block
    assert "Split between players" in block
    assert 'id="parcel-picker"' in block
    assert 'id="split-add"' in block
    assert 'form="wrapup-form"' in block


@pytest.mark.story("U247502")
def test_club_table_page_names_its_table_when_there_are_more(login, club, session, two, club_admin):
    club_table = default_table(session)
    html = login(club_admin).get(url(club, session, club_table)).content.decode()
    assert "Table: Club table" in html


@pytest.mark.story("U247502")
def test_club_table_page_has_no_table_line_when_alone(login, club, session, club_admin):
    html = login(club_admin).get(url(club, session, default_table(session))).content.decode()
    assert "Table:" not in html
