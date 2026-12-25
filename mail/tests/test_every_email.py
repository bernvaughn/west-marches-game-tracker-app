"""Every email the site sends is rendered and checked (E1)."""

import re
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from django.test import RequestFactory

from accounts.models import Club, ClubTransfer, JoinRequest, Membership, User
from mail.models import EmailMessage

pytestmark = pytest.mark.django_db

# Kinds that no code sends. Each has a one-line reason.
EXCLUDED_KINDS = {
    "rsvp": "RSVP buttons are an extra inside session emails, not a message of their own",
    "unsubscribe": "no code queues a message of this kind",
}
# Kinds that the model enum lacks. The table below still covers them.
PLAIN_STRING_KINDS = ("test", "password_changed", "security_upgraded")

ABSOLUTE = ("http://", "https://", "mailto:")
START = datetime(2027, 1, 17, 5, 15, tzinfo=UTC)


@pytest.fixture
def world(settings):
    settings.MAIL_ENABLED = True
    club = Club.objects.create(name="Every Club", slug="every-club", timezone="America/New_York")
    gm = User.objects.create_user(email="gm@example.com", password="pw", display_name="GM")
    member = User.objects.create_user(email="mem@example.com", password="pw", display_name="Mem")
    gm_ms = Membership.objects.create(user=gm, club=club, is_game_master=True, is_club_admin=True)
    mem_ms = Membership.objects.create(user=member, club=club)
    from play_sessions.models import PlaySession

    session = PlaySession.objects.create(
        club=club,
        title="Every Session",
        starts_at=START,
        ends_at=START + timedelta(hours=3),
        location="Tavern",
    )
    return SimpleNamespace(
        club=club, gm=gm, member=member, gm_ms=gm_ms, mem_ms=mem_ms, session=session
    )


def _request():
    return RequestFactory().get("/", HTTP_HOST="testserver")


def _last(kind, to=None):
    qs = EmailMessage.objects.filter(kind=kind)
    if to:
        qs = qs.filter(to_address=to)
    message = qs.order_by("-pk").first()
    assert message is not None, f"no {kind} email was queued"
    return message.subject, message.payload.text, message.payload.html


def _reminder(w):
    from mail.reminders import _send_session_reminder

    _send_session_reminder(w.club, w.session, 1)
    return _last("reminder", w.member.email)


def _cancel(w):
    from mail.builders_sessions import build_cancelled

    return build_cancelled(w.club, w.session)


def _change(w):
    from mail.builders_sessions import build_changed

    return build_changed(w.club, w.session, START - timedelta(days=1), START)


def _digest(w):
    from mail.builders_whats_new import build_whats_new

    found = {"new": [], "ending": [], "later": []}
    return build_whats_new(w.club, w.mem_ms, found)


def _newsletter(w):
    from newsletter.document import freeze
    from newsletter.email import send_newsletter_email
    from newsletter.models import NewsletterIssue

    issue = NewsletterIssue.objects.create(
        club=w.club,
        session=w.session,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.DRAFT,
    )
    freeze(issue, w.gm)
    issue.refresh_from_db()
    assert send_newsletter_email(issue) > 0
    return _last("newsletter", w.member.email)


def _newsletter_reminder(w):
    from newsletter.builders_reminder import build_reminder_email

    return build_reminder_email(w.session)


def _reward_request(w):
    from unittest.mock import patch

    from rewards import notices

    fake = SimpleNamespace(
        message=SimpleNamespace(sender=w.mem_ms), character=SimpleNamespace(pk=1)
    )
    with patch.object(notices, "notify_decision"):
        notices.notify_outcome(fake, "granted", "Your request was granted.")
    return _last("reward_request", w.member.email)


def _calendar_reset(w):
    from play_sessions.feed_notice import send_calendar_reset_notices

    assert send_calendar_reset_notices(w.club) > 0
    return _last("calendar_reset", w.member.email)


def _welcome(w):
    from mail.club_welcome import queue_club_welcome

    queue_club_welcome(_request(), w.member, w.club, w.gm, with_link=True)
    return _last("welcome", w.member.email)


def _sign_in_link(w):
    from mail.sign_in_links import send_sign_in_link

    send_sign_in_link(_request(), w.member)
    return _last("welcome", w.member.email)


def _password_reset(w):
    from mail.sign_in_links import send_password_reset_link

    send_password_reset_link(_request(), w.member)
    return _last("password_reset", w.member.email)


def _confirm_email(w):
    from django.core.cache import cache
    from django.test import Client
    from django.urls import reverse

    cache.clear()
    client = Client()
    client.force_login(w.member)
    response = client.post(
        reverse("mail:change_email", args=[w.club.slug]),
        {"new_email": "new@example.com", "current_password": "pw"},
    )
    assert response.status_code == 200
    return _last("email_change", "new@example.com")


def _email_changed_notice(w):
    from mail.builders_email_change import build_email_changed_notice

    return build_email_changed_notice(
        {
            "user": w.member,
            "club": w.club,
            "old_email": w.member.email,
            "new_email": "new@example.com",
            "site_url": "https://testserver",
        }
    )


def _club_transfer(w):
    from accounts.transfers import transfer_decided

    transfer = ClubTransfer.objects.create(
        club=w.club,
        club_name=w.club.name,
        club_slug=w.club.slug,
        from_owner=w.gm,
        to_owner=w.member,
        created_by=w.gm,
        expires_at=START,
        status=ClubTransfer.Status.ACCEPTED,
    )
    transfer_decided.send(sender=ClubTransfer, transfer=transfer)
    return _last("club_transfer", w.member.email)


def _password_changed(w):
    w.member.set_password("another-pass-123")
    w.member.save()
    return _last("password_changed", w.member.email)


def _security_upgraded(w):
    from mail.builders_password import build_security_upgraded_notice

    return build_security_upgraded_notice({"user": w.member, "club": None})


def _test_email(w):
    from mail.builders_test import build_test_email

    return build_test_email(w.club, w.gm)


def _join_link(w):
    from accounts.models import ClubInviteLink

    return ClubInviteLink.objects.create(
        club=w.club, created_by=w.gm, expires_at=START + timedelta(days=3650)
    )


def _join_confirm(w):
    from accounts.join_confirm import send_confirm

    send_confirm(_request(), w.member, _join_link(w))
    return _last("join_confirm", w.member.email)


def _join_existing(w):
    from accounts.join_confirm import send_existing_notice

    send_existing_notice(_request(), w.member, _join_link(w))
    return _last("join_existing", w.member.email)


def _join_approved(w):
    from accounts.join_confirm import email_approved

    jr = JoinRequest.objects.create(club=w.club, user=w.member)
    email_approved(_request(), jr)
    return _last("join_approved", w.member.email)


def _join_request(w):
    from accounts.join_confirm import email_admins

    jr = JoinRequest.objects.create(club=w.club, user=w.member)
    email_admins(_request(), jr)
    return _last("join_request", w.gm.email)


# kind (or kind:variant), builder returning (subject, text, html), can be turned off.
# "added by part 2": cancel and change get an unsubscribe link in part 2 of the email faults.
CASES = [
    ("welcome", _welcome, False),
    ("welcome:sign_in", _sign_in_link, False),
    ("password_reset", _password_reset, False),
    ("reminder", _reminder, True),
    ("cancel", _cancel, "added by part 2"),
    ("change", _change, "added by part 2"),
    ("digest", _digest, True),
    ("email_change:confirm", _confirm_email, False),
    ("email_change:notice", _email_changed_notice, False),
    ("newsletter", _newsletter, True),
    ("newsletter_reminder", _newsletter_reminder, False),
    ("club_transfer", _club_transfer, False),
    ("calendar_reset", _calendar_reset, False),
    ("reward_request", _reward_request, True),
    ("join_confirm", _join_confirm, False),
    ("join_approved", _join_approved, False),
    ("join_existing", _join_existing, False),
    ("join_request", _join_request, True),
    ("password_changed", _password_changed, False),
    ("security_upgraded", _security_upgraded, False),
    ("test", _test_email, False),
]


def _links(html):
    return re.findall(r'href="([^"]*)"', html)


def _bare_paths(text):
    """Lines of the text that hold a path outside an absolute address."""
    bad = []
    for line in text.splitlines():
        stripped = re.sub(r"https?://\S+", "", line)
        if re.search(r"(^|\s)/(c|mail)/", stripped):
            bad.append(line)
    return bad


@pytest.fixture(params=CASES, ids=[c[0] for c in CASES])
def rendered(request, world):
    name, build, off = request.param
    subject, text, html = build(world)
    return name, off, text, html


@pytest.mark.story("E1")
def test_no_relative_link(rendered):
    name, _off, text, html = rendered
    for href in _links(html):
        assert href.startswith(ABSOLUTE), f"{name}: relative link {href!r}"
    assert not _bare_paths(text), f"{name}: bare path in text"


@pytest.mark.story("E1")
def test_no_empty_brackets(rendered):
    name, _off, text, html = rendered
    assert "()" not in text, f"{name}: empty () in text"
    assert "()" not in html, f"{name}: empty () in HTML"


@pytest.mark.story("E1")
def test_can_be_turned_off_has_unsubscribe(rendered):
    name, off, text, html = rendered
    if off is not True:
        # "added by part 2": cancel and change get the link there, and part 2 turns this on.
        return
    assert "/mail/unsubscribe/" in text, f"{name}: no unsubscribe link in text"
    assert "/mail/unsubscribe/" in html, f"{name}: no unsubscribe link in HTML"


@pytest.mark.story("E1")
def test_every_kind_has_a_case():
    covered = {name.split(":")[0] for name, _build, _off in CASES}
    missing = [
        k.value
        for k in EmailMessage.Kind
        if k.value not in covered and k.value not in EXCLUDED_KINDS
    ]
    assert not missing, f"email kinds with no case: {missing}"
    for kind in PLAIN_STRING_KINDS:
        assert kind in covered
    assert all(EXCLUDED_KINDS.values())
