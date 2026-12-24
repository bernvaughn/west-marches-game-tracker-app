"""Invites > Waiting lists people who have not confirmed their email (story U1048)."""

from unittest import mock

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import JoinRequest, Membership, User
from mail.models import EmailMessage

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1048")]

CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "join-unconfirmed-tests",
    }
}


@pytest.fixture(autouse=True)
def _setup():
    with override_settings(MAIL_ENABLED=True, CACHES=CACHE):
        cache.clear()
        with mock.patch("accounts.ratelimit.time.time", return_value=1_000_000.0):
            yield
        cache.clear()


def _asker(club, admin, email="new@example.com", name="Secret Name", unconfirmed=True):
    link = invites.create_link(club, created_by=admin, label="Flyer")
    user = User.objects.create_user(email, password="pw", display_name=name)
    if unconfirmed:
        user.email_unconfirmed_since = timezone.now()
        user.save(update_fields=["email_unconfirmed_since"])
    return invites.request_to_join(link, user)


def _url(name, club, *args):
    return reverse(f"invites:{name}", args=[club.slug, *args])


def _mails():
    return EmailMessage.objects.filter(kind="join_confirm").count()


def test_page_lists_unconfirmed_email_only(club, club_admin, login):
    jr = _asker(club, club_admin)
    body = login(club_admin).get(_url("requests", club)).content.decode()
    assert "Waiting for them to confirm their email" in body
    assert "new@example.com" in body
    assert "Secret Name" not in body and "Flyer" not in body
    assert "Send the email again" in body
    assert "Approve " not in body
    assert _url("resend", club, jr.pk) in body


def test_group_hidden_when_nobody_unconfirmed(club, club_admin, login):
    _asker(club, club_admin, unconfirmed=False)
    body = login(club_admin).get(_url("requests", club)).content.decode()
    assert "Waiting for them to confirm" not in body


def test_counts_skip_unconfirmed(club, club_admin):
    jr = _asker(club, club_admin)
    assert invites.pending_for_club(club).count() == 0
    assert list(invites.unconfirmed_for_club(club)) == [jr]
    jr.user.email_unconfirmed_since = None
    jr.user.save(update_fields=["email_unconfirmed_since"])
    assert invites.pending_for_club(club).count() == 1
    assert invites.unconfirmed_for_club(club).count() == 0


def test_approve_refused_for_unconfirmed(club, club_admin, login):
    jr = _asker(club, club_admin)
    r = login(club_admin).post(_url("approve", club, jr.pk), follow=True)
    assert "not confirmed their email" in r.content.decode()
    assert not Membership.objects.filter(club=club, user=jr.user).exists()
    jr.refresh_from_db()
    assert jr.status == JoinRequest.Status.PENDING


def test_resend_queues_email(club, club_admin, login):
    jr = _asker(club, club_admin)
    r = login(club_admin).post(_url("resend", club, jr.pk), follow=True)
    assert "We sent a new link to new@example.com" in r.content.decode()
    assert (
        EmailMessage.objects.filter(kind="join_confirm", to_address="new@example.com").count() == 1
    )


def test_resend_replaces_old_link(club, club_admin, login):
    from mail.models import OneTimeToken

    jr = _asker(club, club_admin)
    c = login(club_admin)
    c.post(_url("resend", club, jr.pk))
    c.post(_url("resend", club, jr.pk))
    live = OneTimeToken.objects.filter(purpose="join_confirm", user=jr.user, used_at__isnull=True)
    assert live.count() == 1


def test_resend_limit_is_shared(club, club_admin, login, settings):
    jr = _asker(club, club_admin)
    c = login(club_admin)
    for _ in range(settings.RATELIMIT_JOIN_RESEND_ATTEMPTS):
        c.post(_url("resend", club, jr.pk))
    sent = _mails()
    r = c.post(_url("resend", club, jr.pk), follow=True)
    assert "You sent this email recently" in r.content.decode()
    assert _mails() == sent


def test_person_resends_use_up_admin_slots(club, club_admin, login, settings):
    jr = _asker(club, club_admin)
    person = login(jr.user)
    for _ in range(settings.RATELIMIT_JOIN_RESEND_ATTEMPTS):
        person.post(reverse("join_resend", args=[jr.link.token]))
    sent = _mails()
    r = login(club_admin).post(_url("resend", club, jr.pk), follow=True)
    assert "You sent this email recently" in r.content.decode()
    assert _mails() == sent


def test_resend_for_confirmed_user_sends_nothing(club, club_admin, login):
    jr = _asker(club, club_admin, unconfirmed=False)
    r = login(club_admin).post(_url("resend", club, jr.pk), follow=True)
    assert "already confirmed" in r.content.decode()
    assert _mails() == 0


def test_resend_access(club, club_admin, other_club, club_b_admin, login, player):
    jr = _asker(club, club_admin)
    assert login(club_admin).get(_url("resend", club, jr.pk)).status_code == 405
    assert login(player).post(_url("resend", club, jr.pk)).status_code == 403
    assert login(club_b_admin).post(_url("resend", other_club, jr.pk)).status_code == 404
