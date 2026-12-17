"""Tests for the open-messages source of the review inbox."""

import pytest
from django.urls import reverse

from accounts.inbox_source import SOURCE
from accounts.models import Membership, Message
from accounts.review_inbox import ALREADY_DECIDED, NOT_FOUND, OPEN_PAGE, InboxDecisionError

pytestmark = pytest.mark.story("U575")


@pytest.fixture
def admin(club_admin, login):
    return login(club_admin)


def _url(name, club, *args):
    return reverse(f"accounts:{name}", args=[club.slug, *args])


def _msg(club, user, body="Hello there", **kw):
    membership = Membership.objects.get(user=user, club=club)
    return Message.objects.create(club=club, sender=membership, body=body, **kw)


def _decide(client, club, msg, action):
    data = {"source": "messages", "item_key": str(msg.pk), "action": action}
    return client.post(_url("review_inbox_decide", club), data, HTTP_HX_REQUEST="true")


def test_admin_sees_open_messages_only(admin, club, player, other_club, club_b_member):
    _msg(club, player, "Open one")
    _msg(club, player, "Done one", status=Message.Status.HANDLED)
    _msg(other_club, club_b_member, "Foreign one")
    body = admin.get(_url("review_inbox", club)).content.decode()
    assert "Open one" in body
    assert "Done one" not in body
    assert "Foreign one" not in body


def test_gm_and_player_do_not_see_the_source(login, game_master, player, club):
    _msg(club, player, "Secret words")
    gm = login(game_master)
    assert gm.get(_url("review_inbox", club) + "?source=messages").status_code == 404
    assert "Secret words" not in gm.get(_url("review_inbox", club)).content.decode()
    assert login(player).get(_url("review_inbox", club) + "?source=messages").status_code == 404


def test_preview_shows_fields_and_escapes_body(admin, club, player):
    msg = _msg(club, player, "<script>alert(1)</script>", kind=Message.Kind.STOCK_REQUEST)
    body = admin.get(_url("review_inbox_preview", club, "messages", msg.pk)).content.decode()
    assert "&lt;script&gt;" in body
    assert "<script>alert(1)</script>" not in body
    assert "Player" in body
    assert "Stock request" in body


def test_approve_then_reject_once(admin, club, player):
    first = _msg(club, player, "One")
    second = _msg(club, player, "Two")
    assert "Marked handled." in _decide(admin, club, first, "approve")["HX-Trigger"]
    assert ALREADY_DECIDED in _decide(admin, club, first, "reject")["HX-Trigger"]
    first.refresh_from_db()
    assert first.status == Message.Status.HANDLED
    _decide(admin, club, second, "reject")
    second.refresh_from_db()
    assert second.status == Message.Status.CLOSED


@pytest.mark.parametrize("kind", [Message.Kind.STARTING_REQUEST, Message.Kind.MAGIC_ITEM_REQUEST])
def test_grant_kinds_have_no_quick_actions(admin, club, player, rf, kind):
    msg = _msg(club, player, "Please", kind=kind)
    request = rf.get("/")
    request.club = club
    request.user = player
    (item,) = SOURCE.items(request)
    assert not item.quick_approve and not item.quick_reject
    assert item.open_url == _url("message_inbox", club) + f"?status=open&kind={kind}"
    for action in ("approve", "reject"):
        assert OPEN_PAGE in _decide(admin, club, msg, action)["HX-Trigger"]
    msg.refresh_from_db()
    assert msg.status == Message.Status.OPEN


@pytest.mark.parametrize("kind", [Message.Kind.MESSAGE, Message.Kind.STOCK_REQUEST])
def test_plain_kinds_have_quick_actions(club, player, rf, kind):
    msg = _msg(club, player, "Hi", kind=kind)
    request = rf.get("/")
    request.club = club
    (item,) = SOURCE.items(request)
    assert item.quick_approve and item.quick_reject
    assert item.open_url == _url("message_detail", club, msg.pk)


def test_other_club_message_is_not_reachable(admin, club, other_club, club_b_member, rf):
    foreign = _msg(other_club, club_b_member, "Foreign")
    assert admin.get(_url("review_inbox_preview", club, "messages", foreign.pk)).status_code == 404
    _decide(admin, club, foreign, "approve")
    foreign.refresh_from_db()
    assert foreign.status == Message.Status.OPEN
    request = rf.get("/")
    request.club = club
    with pytest.raises(InboxDecisionError, match=NOT_FOUND):
        SOURCE.decide(request, str(foreign.pk), "approve", "")
    assert admin.get(_url("review_inbox_preview", club, "messages", "abc")).status_code == 404
