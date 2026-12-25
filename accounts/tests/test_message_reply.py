import pytest
from django.urls import reverse

from accounts.dashboard_providers import MyMessagesDashboardProvider
from accounts.messages import set_reply
from accounts.models import Membership, Message
from player_items.models import PlayerNotice

pytestmark = pytest.mark.story("U1385")

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def msg(club, player, character):
    return Message.objects.create(
        club=club,
        sender=Membership.objects.get(user=player, club=club),
        character=character,
        body="Please give me the silver ring",
    )


def confirm_url(club, msg, status):
    return reverse("accounts:message_status_confirm", args=[club.slug, msg.pk, status])


def status_url(club, msg):
    return reverse("accounts:message_status", args=[club.slug, msg.pk])


def detail_url(club, msg):
    return reverse("accounts:message_detail", args=[club.slug, msg.pk])


def test_confirm_step_shows_reply_box(club, club_admin, msg, login):
    c = login(club_admin)
    for status in ("handled", "closed"):
        assert "Reply to the player" in c.get(confirm_url(club, msg, status), **HX).content.decode()
    msg.status = "handled"
    msg.save()
    assert "Reply to the player" not in c.get(confirm_url(club, msg, "open"), **HX).content.decode()


@pytest.mark.parametrize("status", ["handled", "closed"])
def test_post_stores_reply_and_notifies(club, club_admin, player, msg, login, status):
    r = login(club_admin).post(
        status_url(club, msg), {"status": status, "reply": "  Done, check your pack.  "}
    )
    assert r.status_code == 302
    msg.refresh_from_db()
    assert msg.status == status
    assert msg.reply == "Done, check your pack."
    assert msg.replied_by == club_admin
    assert msg.replied_at is not None
    notices = PlayerNotice.objects.filter(membership=msg.sender)
    assert notices.count() == 1
    assert "Done, check your pack." in notices.get().text


def test_no_reply_no_notice_and_repeat_sends_one(club, club_admin, msg, login):
    c = login(club_admin)
    c.post(status_url(club, msg), {"status": "handled", "reply": ""})
    msg.refresh_from_db()
    assert msg.status == "handled" and msg.reply == ""
    assert not PlayerNotice.objects.exists()
    for _ in range(2):
        c.post(status_url(club, msg), {"status": "handled", "reply": "Hello"})
    assert PlayerNotice.objects.count() == 1


def test_reopen_ignores_reply(club, club_admin, msg, login):
    msg.status = "handled"
    msg.save()
    login(club_admin).post(status_url(club, msg), {"status": "open", "reply": "Ignored"})
    msg.refresh_from_db()
    assert msg.status == "open" and msg.reply == ""


def test_gm_cannot_post(club, game_master, msg, login):
    r = login(game_master).post(status_url(club, msg), {"status": "handled", "reply": "Hi"})
    assert r.status_code == 403
    msg.refresh_from_db()
    assert msg.reply == ""


def test_player_sees_reply_and_closed_wording(club, player, msg, login):
    c = login(player)
    msg.status = "closed"
    msg.save()
    page = c.get(detail_url(club, msg)).content.decode()
    assert "Closed by a club admin" in page
    assert "handled" not in page.lower().split("admin response")[1]
    msg.reply = "Come see me Friday"
    msg.save()
    page = c.get(detail_url(club, msg)).content.decode()
    assert "Reply from a club admin" in page and "Come see me Friday" in page
    assert "Closed by a club admin" not in page


def test_dashboard_preview(club, msg):
    preview = MyMessagesDashboardProvider()._get_admin_note_preview
    msg.status = "handled"
    assert preview(msg) == "Admin handled this message"
    msg.status = "closed"
    assert preview(msg) == "Closed by a club admin"
    msg.reply = "Bring gold"
    assert preview(msg) == "Reply: Bring gold"


def test_set_reply_empty_writes_nothing(club, club_admin, msg):
    assert set_reply(msg, "   ", club_admin) is False
    msg.refresh_from_db()
    assert msg.reply == "" and msg.replied_at is None
    assert not PlayerNotice.objects.exists()
