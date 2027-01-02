from datetime import timedelta
from unittest import mock

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.utils import timezone

from accounts import review_inbox
from accounts.models import Membership
from accounts.review_inbox import InboxDecisionError
from ledger.models import LedgerEntry
from play_sessions.hooks_table_updates import SOURCE
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.table_updates import approve_update
from play_sessions.tables import DRAFT, table_state
from play_sessions.wrapup import WrapupData, WrapupError
from player_characters.models import Character
from player_items.models import PlayerNotice
from tests.html_utils import strip_tokens

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U1003"),
    pytest.mark.story("U995"),
]

Status = TableUpdate.Status


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club, title="Night", starts_at=timezone.now() + timedelta(days=1)
    )


@pytest.fixture
def guest(club):
    from django.contrib.auth import get_user_model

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


def post_data(chars, item, xp=450, **extra):
    aria = chars["aria"].pk
    data = {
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
    data.update(extra)
    return data


def nothing_applied(table):
    assert not SessionWrapup.objects.filter(table=table).exists()
    assert not LedgerEntry.objects.exists()


def test_gm_sees_the_update_in_the_wrapup_form(club, game_master, login, update, item):
    response = login(game_master).get(url(club, update))
    body = response.content.decode()
    assert response.status_code == 200
    assert 'value="300"' in body
    assert item.name in body
    assert "They won." in body
    assert "Nothing reaches a character until you approve it." in body


def test_every_row_shows_its_value_fields(club, game_master, login, update, chars):
    body = login(game_master).get(url(club, update)).content.decode()
    aria = chars["aria"].pk
    assert f'name="c{aria}-xp"' in body
    assert f'name="items_{aria}-0-item"' in body
    assert "<div hidden>" not in body


def test_approve_applies_the_edited_form(club, game_master, login, update, chars, item, table):
    response = login(game_master).post(url(club, update), post_data(chars, item, xp=450))
    assert response.status_code == 302
    update.refresh_from_db()
    wrapup = SessionWrapup.objects.get(table=table)
    assert update.status == Status.APPLIED
    assert update.decided_by == game_master
    assert update.decided_at is not None
    assert update.wrapup == wrapup
    chars["aria"].refresh_from_db()
    assert chars["aria"].xp == 450
    assert LedgerEntry.objects.filter(character=chars["aria"]).exists()


def test_approve_with_reward_for_the_guests_own_character(
    club, game_master, login, update, chars, item
):
    gus = chars["gus"].pk
    data = post_data(
        chars,
        item,
        **{
            f"c{gus}-played": "on",
            f"c{gus}-xp": "100",
            f"items_{gus}-TOTAL_FORMS": "0",
        },
    )
    login(game_master).post(url(club, update), data)
    update.refresh_from_db()
    assert update.status == Status.APPLIED
    chars["gus"].refresh_from_db()
    assert chars["gus"].xp == 100


def test_approve_agent_update_with_no_attendance(club, game_master, login, update, chars, item):
    update.source = TableUpdate.Source.AGENT
    update.proposed_by = None
    update.save()
    response = login(game_master).post(url(club, update), post_data(chars, item))
    assert response.status_code == 302
    update.refresh_from_db()
    assert update.status == Status.APPLIED


def test_failed_save_leaves_the_update_pending(
    club, game_master, login, update, chars, item, table
):
    with mock.patch("play_sessions.table_updates.save_wrapup", side_effect=WrapupError("Nope.")):
        response = login(game_master).post(url(club, update), post_data(chars, item))
    assert response.status_code == 200
    assert "Nope." in response.content.decode()
    update.refresh_from_db()
    assert update.status == Status.PENDING
    nothing_applied(table)


def test_send_back_needs_a_note(club, game_master, login, update, table):
    response = login(game_master).post(url(club, update), {"action": "send_back", "note": "  "})
    assert response.status_code == 200
    assert "Write a note that says what to fix." in response.content.decode()
    update.refresh_from_db()
    assert update.status == Status.PENDING


def test_send_back_returns_the_table_to_draft(club, game_master, login, update, table):
    response = login(game_master).post(
        url(club, update), {"action": "send_back", "note": "Fix the XP."}
    )
    assert response.status_code == 302
    update.refresh_from_db()
    assert update.status == Status.RETURNED
    assert update.note == "Fix the XP."
    assert table_state(table) == DRAFT
    nothing_applied(table)


def test_reject_applies_nothing(club, game_master, login, update, table):
    response = login(game_master).post(url(club, update), {"action": "reject"})
    assert response.status_code == 302
    update.refresh_from_db()
    assert update.status == Status.REJECTED
    nothing_applied(table)


@pytest.mark.parametrize("action", ["approve", "send_back", "reject"])
def test_the_guest_cannot_decide_their_own_update(club, guest, login, update, action, table):
    client = login(guest)
    assert client.get(url(club, update)).status_code == 403
    response = client.post(url(club, update), {"action": action, "note": "x"})
    assert response.status_code == 403
    update.refresh_from_db()
    assert update.status == Status.PENDING
    with pytest.raises(PermissionDenied):
        approve_update(update, guest, WrapupData())


def test_a_plain_player_gets_403(club, player, login, update):
    assert login(player).get(url(club, update)).status_code == 403


def test_other_club_gets_404(other_club, update, login):
    from django.contrib.auth import get_user_model

    gm = get_user_model().objects.create_user("x@example.com", "pw", display_name="X")
    Membership.objects.create(user=gm, club=other_club, is_game_master=True)
    response = login(gm).get(url(other_club, update))
    assert response.status_code == 404


@pytest.mark.parametrize(("action", "word"), [("send_back", "sent back"), ("reject", "rejected")])
def test_proposer_gets_a_notice_with_the_note(
    club, game_master, login, update, guest, action, word
):
    login(game_master).post(url(club, update), {"action": action, "note": "Check loot."})
    notice = PlayerNotice.objects.get(membership__user=guest)
    assert f"was {word}." in notice.text
    assert "Check loot." in notice.text


def test_approve_notifies_the_proposer(club, game_master, login, update, chars, item, guest):
    login(game_master).post(url(club, update), post_data(chars, item))
    notice = PlayerNotice.objects.get(membership__user=guest)
    assert "was approved." in notice.text


def test_a_second_decision_changes_nothing(club, game_master, login, update):
    client = login(game_master)
    client.post(url(club, update), {"action": "reject", "note": "No."})
    client.post(url(club, update), {"action": "send_back", "note": "Later."})
    update.refresh_from_db()
    assert update.status == Status.REJECTED
    assert update.note == "No."
    assert PlayerNotice.objects.count() == 1
    assert "Rejected" in client.get(url(club, update)).content.decode()


def test_inbox_lists_and_rejects(club, game_master, guest, update, rf):
    request = rf.get("/")
    request.club = club
    request.user = game_master
    items = SOURCE.items(request)
    assert [i.item_key for i in items] == [str(update.pk)]
    assert items[0].open_url == url(club, update)
    assert "Aria" in SOURCE.preview(request, str(update.pk))
    with pytest.raises(InboxDecisionError):
        SOURCE.decide(request, str(update.pk), "approve", "")
    assert SOURCE.decide(request, str(update.pk), "reject", "why") == "Update rejected."
    update.refresh_from_db()
    assert update.status == Status.REJECTED
    assert update.note == "why"
    request.user = guest
    assert SOURCE.items(request) == []


def test_source_is_registered():
    from accounts.review_inbox import _sources

    assert _sources["table_updates"] is SOURCE
    assert review_inbox.register(SOURCE) is SOURCE


@pytest.fixture
def mixed(club, session, chars, guest, player, table, game_master):
    """A Yes, a Maybe and a no-answer character, all named in one update."""
    mine = Membership.objects.get(user=player, club=club)
    theirs = Membership.objects.get(user=guest, club=club)
    maybe_member = Membership.objects.get(user=game_master, club=club)
    PlayerRSVP.objects.filter(session=session, member=theirs).update(answer="maybe")
    maybe = chars["gus"]
    silent = Character.objects.create(club=club, owner=maybe_member, name="Silent")
    yes = chars["aria"]
    assert mine
    payload = {
        "played": [yes.pk, maybe.pk, silent.pk],
        "characters": [
            {"character_id": c.pk, "xp": 150, "points": 2, "coins_cp": 2000}
            for c in (yes, maybe, silent)
        ],
        "recap": "",
    }
    update = TableUpdate.objects.create(
        table=table,
        source=TableUpdate.Source.AGENT,
        payload=payload,
    )
    return update, (yes, maybe, silent)


def _post_all(group):
    data = {"action": "approve", "recap": ""}
    for c in group:
        data[f"c{c.pk}-played"] = "on"
        data[f"c{c.pk}-xp"] = "150"
        data[f"c{c.pk}-coins_gp"] = "20"
        data[f"items_{c.pk}-TOTAL_FORMS"] = "0"
        data[f"items_{c.pk}-INITIAL_FORMS"] = "0"
    return data


def test_non_yes_characters_are_on_the_review_page(club, game_master, login, mixed):
    update, group = mixed
    response = login(game_master).get(url(club, update))
    body = response.content.decode()
    for c in group:
        assert f'data-wrapup-row="{c.pk}"' in body
    assert body.count("Did not say yes") == 2
    assert "150 XP each to 3 characters" in response.context["give_text"]


def test_approve_rewards_every_named_character(club, game_master, login, mixed, table):
    update, group = mixed
    response = login(game_master).post(url(club, update), _post_all(group))
    assert response.status_code == 302
    update.refresh_from_db()
    assert update.status == Status.APPLIED
    for c in group:
        c.refresh_from_db()
        assert c.xp == 150
        assert LedgerEntry.objects.filter(character=c).exists()
        assert SessionAttendance.objects.filter(character=c, played=True).exists()


def test_review_lists_a_character_who_cannot_be_applied(club, game_master, login, mixed):
    update, (yes, maybe, silent) = mixed
    silent.died_on = timezone.now().date()
    silent.save()
    response = login(game_master).get(url(club, update))
    body = response.content.decode()
    assert f'data-wrapup-row="{silent.pk}"' not in body
    assert "Silent has died since the update was sent." in body
    assert response.context["skipped"] == [("Silent", "has died since the update was sent")]


def test_proposed_characters_render_first(club, game_master, login, update, chars):
    body = strip_tokens(login(game_master).get(url(club, update)).content.decode())
    assert body.index("Aria") < body.index("Gus")
    assert 'data-wm-short="Approve"' in body


@pytest.mark.parametrize("n,word", [(1, "item"), (2, "items")])
def test_preview_counts_items_with_the_right_plural(
    club, game_master, update, chars, item, rf, n, word
):
    update.payload["characters"][0]["items"] = [
        {"item_id": item.pk, "quantity": 1} for _ in range(n)
    ]
    update.save()
    request = rf.get("/")
    request.club = club
    request.user = game_master
    assert f"{n} {word}" in SOURCE.preview(request, str(update.pk))
    assert f"{n} {word}s" not in SOURCE.preview(request, str(update.pk))


@pytest.mark.story("U1456")
def test_review_note_sits_in_the_save_bar_with_send_back(club, game_master, login, update):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(login(game_master).get(url(club, update)).content, "html.parser")
    bar = soup.select_one(".wm-save-bar")
    assert bar.select_one("textarea[name=note]")
    assert bar.select_one("button[value=send_back]")


@pytest.mark.story("U1456")
def test_blank_send_back_error_shows_in_the_save_bar(club, game_master, login, update):
    from bs4 import BeautifulSoup

    response = login(game_master).post(url(club, update), {"action": "send_back", "note": " "})
    bar = BeautifulSoup(response.content, "html.parser").select_one(".wm-save-bar")
    assert "Write a note that says what to fix." in bar.get_text()


@pytest.mark.story("U2511")
@pytest.mark.parametrize(
    "points, expected", [(-1, "-1 point"), ("-2", "-2 points"), (1, "+1 point")]
)
def test_review_shows_signed_rewards(club, game_master, login, update, points, expected):
    update.payload["characters"][0].update(points=points, xp=-10)
    update.save()
    soup = _soup(login(game_master).get(url(club, update)))
    summary = soup.select_one("[data-review-summary]").get_text(" ", strip=True)
    assert expected in summary
    assert "-10 XP" in summary
    assert "+-" not in summary


def _soup(response):
    from bs4 import BeautifulSoup

    return BeautifulSoup(response.content, "html.parser")


@pytest.mark.story("U2357")
def test_summary_lists_the_proposal_and_the_form_is_closed(club, game_master, login, update, item):
    soup = _soup(login(game_master).get(url(club, update)))
    summary = soup.select_one("[data-review-summary]").get_text(" ", strip=True)
    assert "Aria" in summary
    assert "+300 XP" in summary
    assert item.name in summary
    assert "They won." in summary
    fold = soup.select_one("details[data-review-change]")
    assert fold is not None
    assert not fold.has_attr("open")


@pytest.mark.story("U2357")
def test_summary_when_no_one_played(club, game_master, login, update):
    update.payload = {"played": [], "characters": [], "recap": "Game canceled."}
    update.save(update_fields=["payload"])
    soup = _soup(login(game_master).get(url(club, update)))
    summary = soup.select_one("[data-review-summary]")
    assert "No one is marked as played." in summary.get_text()
    assert "Game canceled." in summary.get_text()


@pytest.mark.story("U2357")
def test_guest_gm_own_character_gets_a_no_reward_line(club, game_master, login, update, chars):
    soup = _soup(login(game_master).get(url(club, update)))
    own = soup.select_one(f'[data-wrapup-row="{chars["gus"].pk}"]')
    assert "gets no reward" in own.get_text()
    assert not own.select("input[name$=-xp]")


@pytest.mark.story("U2357")
def test_a_character_who_did_not_play_shows_one_line(club, game_master, login, update, chars):
    from django.contrib.auth import get_user_model

    other = get_user_model().objects.create_user("o@example.com", "pw", display_name="Other")
    member = Membership.objects.create(user=other, club=club)
    PlayerRSVP.objects.create(session=update.table.session, member=member, answer="yes")
    Character.objects.create(club=club, owner=member, name="Bystander")
    soup = _soup(login(game_master).get(url(club, update)))
    row = soup.select_one("[data-review-not-played]")
    assert "Did not play" in row.get_text()
    assert row.select_one("input[type=checkbox][name$=-played]")


@pytest.mark.story("U2357")
def test_approve_without_edits_applies_the_payload(club, game_master, login, update, chars, table):
    aria = chars["aria"].pk
    data = {
        f"c{aria}-played": "on",
        f"c{aria}-xp": "300",
        f"items_{aria}-TOTAL_FORMS": "0",
        f"items_{aria}-INITIAL_FORMS": "0",
        f"items_{chars['gus'].pk}-TOTAL_FORMS": "0",
        f"items_{chars['gus'].pk}-INITIAL_FORMS": "0",
        "recap": "They won.",
        "action": "approve",
    }
    assert login(game_master).post(url(club, update), data).status_code == 302
    update.refresh_from_db()
    assert update.status == Status.APPLIED
    chars["aria"].refresh_from_db()
    assert chars["aria"].xp == 300


@pytest.mark.story("U2357")
def test_send_back_with_a_note_and_reject(club, game_master, login, update, table):
    response = login(game_master).post(
        url(club, update), {"action": "send_back", "note": "Fix the XP."}
    )
    assert response.status_code == 302
    update.refresh_from_db()
    assert update.status == Status.RETURNED
    assert update.note == "Fix the XP."


@pytest.mark.story("U2357")
def test_reject_still_works_from_the_new_page(club, game_master, login, update):
    login(game_master).post(url(club, update), {"action": "reject", "note": ""})
    update.refresh_from_db()
    assert update.status == Status.REJECTED


@pytest.mark.story("U2357")
def test_a_bad_approve_reopens_the_fold(club, game_master, login, update, chars, item):
    data = post_data(chars, item, xp="-5")
    response = login(game_master).post(url(club, update), data)
    assert response.status_code == 200
    fold = _soup(response).select_one("details[data-review-change]")
    assert fold.has_attr("open")
    update.refresh_from_db()
    assert update.status == Status.PENDING


@pytest.mark.story("U247001")
@pytest.mark.parametrize(("cp", "shown"), [(1000, "+10 gp"), (12345, "+123 gp 4 sp 5 cp")])
def test_review_shows_coins_as_the_saved_summary_does(
    club, game_master, login, update, chars, cp, shown
):
    update.payload["characters"][0]["coins_cp"] = cp
    update.save()
    body = login(game_master).get(url(club, update)).content.decode()
    start = body.index("data-wrapup-extras>") + len("data-wrapup-extras>")
    fold = body[start : body.index("</small>", start)]
    assert fold.startswith(shown)
    assert "pp" not in fold
