"""A sent-back update reopens as sent. A table with an update waiting warns the GM."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.table_updates import CLOSED_ALREADY_DONE, CLOSED_BY_WRAPUP
from player_characters.models import Character
from player_items.models import PlayerNotice

Status = TableUpdate.Status


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(days=1)
    )


@pytest.fixture
def guest(club):
    user = get_user_model().objects.create_user("guest@example.com", "pw", display_name="Guest")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def chars(club, session, player, guest):
    mine = Membership.objects.get(user=player, club=club)
    theirs = Membership.objects.get(user=guest, club=club)
    for member in (mine, theirs):
        PlayerRSVP.objects.create(session=session, member=member, answer="yes")
    return {
        "aria": Character.objects.create(club=club, owner=mine, name="Aria"),
        "gus": Character.objects.create(club=club, owner=theirs, name="Gus"),
    }


@pytest.fixture
def table(session, guest):
    return SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True, name="Cellar")


@pytest.fixture
def update(table, guest, chars, item):
    return TableUpdate.objects.create(
        table=table,
        source=TableUpdate.Source.GUEST,
        proposed_by=guest,
        payload={
            "played": [chars["aria"].pk],
            "characters": [
                {
                    "character_id": chars["aria"].pk,
                    "xp": 300,
                    "items": [{"item_id": item.pk, "quantity": 1}],
                }
            ],
            "recap": "They won.",
        },
    )


def url(club, update):
    return reverse(
        "play_sessions:table_update", args=[club.slug, update.table.session_id, update.pk]
    )


def post_data(chars, item, xp=450):
    aria = chars["aria"].pk
    return {
        f"c{aria}-played": "on",
        f"c{aria}-xp": str(xp),
        f"items_{aria}-TOTAL_FORMS": "1",
        f"items_{aria}-INITIAL_FORMS": "0",
        f"items_{aria}-MIN_NUM_FORMS": "0",
        f"items_{aria}-MAX_NUM_FORMS": "20",
        f"items_{aria}-0-item": str(item.pk),
        f"items_{aria}-0-quantity": "2",
        f"items_{chars['gus'].pk}-TOTAL_FORMS": "0",
        f"items_{chars['gus'].pk}-INITIAL_FORMS": "0",
        "recap": "They won big.",
        "action": "approve",
    }


def wrapup_url(table):
    base = reverse("play_sessions:wrapup", args=[table.session.club.slug, table.session_id])
    return f"{base}?table={table.pk}"


def _send_back(update, game_master, note="Fix the XP."):
    update.status = Status.RETURNED
    update.note = note
    update.decided_by = game_master
    update.save()


@pytest.mark.story("U1003")
def test_sent_back_update_reopens_with_content_and_note(
    login, guest, game_master, update, table, item
):
    _send_back(update, game_master, "Fix the XP.\nThanks.")
    body = login(guest).get(wrapup_url(table)).content.decode()
    assert "A GM sent this back" in body
    assert "Fix the XP.<br>Thanks." in body
    assert 'value="300"' in body
    assert "They won." in body
    assert item.name in body


@pytest.mark.story("U1003")
def test_another_users_returned_update_does_not_prefill(login, player, game_master, update, table):
    _send_back(update, game_master)
    body = login(game_master).get(wrapup_url(table)).content.decode()
    assert "A GM sent this back" not in body
    assert "They won." not in body


@pytest.mark.story("U1003")
def test_a_newer_update_hides_the_note(login, guest, game_master, update, table, chars):
    _send_back(update, game_master)
    TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=guest, payload={}
    )
    body = login(guest).get(wrapup_url(table)).content.decode()
    assert "A GM sent this back" not in body
    assert "Waiting for another GM" in body


@pytest.mark.story("U993")
def test_gm_sees_a_warning_and_link_for_a_waiting_table(club, login, game_master, update, table):
    body = login(game_master).get(wrapup_url(table)).content.decode()
    assert "Review it first" in body
    assert url(club, update) in body


@pytest.mark.story("U993")
def test_gm_wrapup_closes_the_waiting_update(login, club_admin, guest, update, table, chars, item):
    SessionAttendance.objects.create(
        session=table.session, table=table, character=chars["aria"], played=True
    )
    data = post_data(chars, item)
    data.pop("action")
    data["table"] = str(table.pk)
    response = login(club_admin).post(wrapup_url(table), data)
    assert response.status_code == 302
    assert SessionWrapup.objects.filter(table=table, undone_at__isnull=True).exists()
    assert not TableUpdate.objects.filter(table=table, status=Status.PENDING).exists()
    update.refresh_from_db()
    assert update.status == Status.REJECTED
    assert update.note == CLOSED_BY_WRAPUP
    assert PlayerNotice.objects.filter(text__contains="rejected").exists()


@pytest.mark.story("U993")
def test_approve_on_a_done_table_closes_the_update(
    club, login, game_master, update, table, chars, item
):
    SessionWrapup.objects.create(session=table.session, created_by=game_master, table=table)
    response = login(game_master).post(url(club, update), post_data(chars, item))
    assert response.status_code == 302
    update.refresh_from_db()
    assert update.status == Status.REJECTED
    assert update.note == CLOSED_ALREADY_DONE


def dashboard(client, club):
    return client.get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()


@pytest.mark.story("U2361")
def test_guest_follows_notice_and_resends(
    club, login, guest, game_master, update, table, chars, item
):
    login(game_master).post(url(club, update), {"action": "send_back", "note": "Fix the XP."})
    client = login(guest)
    link = wrapup_url(table)
    assert f'href="{link}">Fix the update</a>' in dashboard(client, club)
    assert "Fix the XP." in client.get(link).content.decode()
    notice = PlayerNotice.objects.get(table_update=update)

    char = chars["aria"]
    SessionAttendance.objects.create(
        session=table.session, table=table, character=char, played=True
    )
    data = post_data(chars, item)
    data.pop("action")
    data.update(table=table.pk, once_token="resend")
    assert client.post(link, data).status_code == 302
    assert TableUpdate.objects.filter(table=table, status=Status.PENDING).exists()
    notice.refresh_from_db()
    assert notice.dismissed_at is not None
    assert "Fix the update" not in dashboard(client, club)


@pytest.mark.story("U2361")
def test_approval_replaces_open_return_for_this_table(
    club, login, guest, game_master, update, table, chars, item
):
    gm = login(game_master)
    gm.post(url(club, update), {"action": "send_back", "note": "Fix the XP."})
    other_session = PlaySession.objects.create(club=club, title="Other", starts_at=timezone.now())
    other = SessionTable.objects.create(session=other_session, gm=guest, gm_is_guest=True)
    unrelated = TableUpdate.objects.create(
        table=other, source=TableUpdate.Source.GUEST, proposed_by=guest, payload={}
    )
    gm.post(url(club, unrelated), {"action": "send_back", "note": "Check loot."})
    revised = TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=guest, payload=update.payload
    )
    gm.post(url(club, revised), post_data(chars, item))
    notices = PlayerNotice.objects.filter(membership__user=guest, dismissed_at__isnull=True)
    assert set(notices.values_list("table_update_id", flat=True)) == {revised.pk, unrelated.pk}
    client = login(guest)
    link = wrapup_url(table)
    body = dashboard(client, club)
    assert f'href="{link}">See what was applied</a>' in body
    assert "Fix the XP." not in body
    assert client.get(link).context["summary"]["wrapup"].table == table


@pytest.mark.story("U2361")
def test_rejected_notice_has_no_wrapup_action(club, login, guest, game_master, update):
    login(game_master).post(url(club, update), {"action": "reject"})
    body = dashboard(login(guest), club)
    assert "was rejected." in body
    assert "Fix the update" not in body
    assert "See what was applied" not in body


@pytest.mark.story("U2361")
@pytest.mark.browser
def test_guest_opens_sent_back_table_at_375(live_server, club, guest, game_master, update, table):
    from playwright.sync_api import expect, sync_playwright

    from play_sessions.table_updates import send_back_update
    from tests.browser import new_page, session_cookie

    send_back_update(update, game_master, "Fix the XP.")
    cookie = session_cookie(guest)
    with sync_playwright() as pw:
        browser, page = new_page(
            pw, live_server, cookie, width=375, height=800, color_scheme="light"
        )
        try:
            page.goto(live_server.url + reverse("accounts:player_dashboard", args=[club.slug]))
            notices = page.locator("#dashboard-card-notices")
            notices.get_by_role("link", name="Fix the update").click()
            expect(page).to_have_url(live_server.url + wrapup_url(table))
            expect(page.locator("body")).to_contain_text("Fix the XP.")
        finally:
            browser.close()
