"""A free-text message in the review inbox: buttons and reply (U1469)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import review_inbox as registry
from accounts.models import Membership, Message
from accounts.tests._inbox_fake import FakeSource
from player_items.models import PlayerNotice

pytestmark = pytest.mark.story("U1469")


@pytest.fixture
def admin(club_admin, login):
    return login(club_admin)


def _url(name, club, *args):
    return reverse(f"accounts:{name}", args=[club.slug, *args])


def _msg(club, user):
    membership = Membership.objects.get(user=user, club=club)
    return Message.objects.create(club=club, sender=membership, body="Can I swap my sword?")


def _decide(client, club, msg, action, reason=""):
    data = {"source": "messages", "item_key": str(msg.pk), "action": action, "reason": reason}
    return client.post(_url("review_inbox_decide", club), data, HTTP_HX_REQUEST="true")


def test_list_and_preview_use_message_labels(admin, club, player):
    msg = _msg(club, player)
    listing = admin.get(_url("review_inbox", club)).content.decode()
    assert "Mark handled" in listing
    assert "Close" in listing
    assert ">Approve<" not in listing
    assert ">Reject<" not in listing
    body = admin.get(_url("review_inbox_preview", club, "messages", msg.pk)).content.decode()
    assert "Mark handled" in body
    assert "Reply to the player (optional)" in body
    assert ">Approve<" not in body
    assert ">Reject<" not in body
    assert 'hx-include="#inbox-reason"' in body


def test_other_source_keeps_default_labels(admin, club):
    fake = FakeSource(key="fake", label="Fake queue")
    registry.register(fake)
    try:
        fake.add("1", timezone.now())
        body = admin.get(_url("review_inbox_preview", club, "fake", "1")).content.decode()
    finally:
        registry.unregister("fake")
    assert ">Approve<" in body
    assert ">Reject<" in body
    assert "Reason (optional)" in body
    assert "hx-include" not in body


def test_reject_with_reason_stores_reply_and_notifies(admin, club, player):
    msg = _msg(club, player)
    resp = _decide(admin, club, msg, "reject", "No swaps this month.")
    assert "Reply sent." in resp["HX-Trigger"]
    msg.refresh_from_db()
    assert msg.status == Message.Status.CLOSED
    assert msg.reply == "No swaps this month."
    assert msg.replied_by is not None
    assert PlayerNotice.objects.count() == 1


def test_approve_with_reason_stores_reply(admin, club, player):
    msg = _msg(club, player)
    _decide(admin, club, msg, "approve", "Done, see you Friday.")
    msg.refresh_from_db()
    assert msg.status == Message.Status.HANDLED
    assert msg.reply == "Done, see you Friday."
    assert PlayerNotice.objects.count() == 1


def test_empty_reason_sends_no_reply(admin, club, player):
    msg = _msg(club, player)
    resp = _decide(admin, club, msg, "approve")
    assert "Marked handled." in resp["HX-Trigger"]
    assert "Reply sent." not in resp["HX-Trigger"]
    msg.refresh_from_db()
    assert msg.reply == ""
    assert PlayerNotice.objects.count() == 0
