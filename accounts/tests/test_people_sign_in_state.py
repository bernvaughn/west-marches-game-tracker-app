from datetime import timedelta

import pytest
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership, User
from mail.models import EmailMessage, OneTimeToken
from mail.tokens import issue, peek

pytestmark = [pytest.mark.django_db, pytest.mark.story("E13")]


def _pending(club, email="new@example.com", expires=None, **flags):
    user = User.objects.create_user(email, password="pw", display_name=email.split("@")[0])
    user.must_change_password = True
    user.temporary_password_expires_at = expires
    user.save()
    Membership.objects.create(user=user, club=club, **flags)
    return user


def _page(client, club):
    return client.get(reverse("accounts:index", args=[club.slug])).content.decode()


def _token(user, club, expires_at, used=False):
    issue("welcome", user, club=club)
    OneTimeToken.objects.filter(user=user).update(
        expires_at=expires_at, used_at=timezone.now() if used else None
    )


def test_temporary_password_boundary(club, club_admin, login):
    now = timezone.now()
    _pending(club, "exp@example.com", expires=now - timedelta(seconds=1))
    _pending(club, "act@example.com", expires=now + timedelta(days=1))
    client = login(club_admin)
    html = _page(client, club)
    assert html.count("Temporary password expired") == 1
    assert html.count("Temporary password active") == 1
    assert html.count("No password yet") == 2
    assert html.count("No link sent") == 2


def test_link_states(club, club_admin, login):
    now = timezone.now()
    a = _pending(club, "a@example.com")
    b = _pending(club, "b@example.com")
    c = _pending(club, "c@example.com")
    _token(a, club, now + timedelta(days=2))
    _token(b, club, now - timedelta(seconds=1))
    _token(c, club, now + timedelta(days=2), used=True)
    html = _page(login(club_admin), club)
    assert html.count("Link active until") == 1
    assert (now + timedelta(days=2)).strftime("%Y") in html
    assert html.count("Link expired") == 2
    assert "No link sent" not in html


def test_password_set_member_has_no_state(club, club_admin, player, login):
    html = _page(login(club_admin), club)
    assert "No password yet" not in html
    assert "Email a new sign-in link" not in html


def test_club_scoping(club, other_club, club_admin, club_b_admin, login):
    user = _pending(club, "scoped@example.com")
    Membership.objects.create(user=user, club=other_club)
    _token(user, club, timezone.now() + timedelta(days=3))
    assert "Link active until" in _page(login(club_admin), club)
    assert "No link sent" in _page(login(club_b_admin), other_club)
    _token(user, None, timezone.now() + timedelta(days=3))
    assert "Link active until" in _page(login(club_b_admin), other_club)


@pytest.mark.parametrize("role", ["player", "game_master"])
def test_non_admin_sees_nothing(request, role, club, login):
    _pending(club)
    html = _page(login(request.getfixturevalue(role)), club)
    assert "No password yet" not in html
    assert "welcome/resend" not in html


def test_token_lookup_is_one_query(club, club_admin, login):
    client = login(club_admin)
    for i in range(4):
        _pending(club, f"more{i}@example.com")
    with CaptureQueriesContext(connection) as ctx:
        client.get(reverse("accounts:index", args=[club.slug]))
    assert sum("mail_onetimetoken" in q["sql"] for q in ctx.captured_queries) == 1


def _resend(client, club, membership):
    url = reverse("mail:welcome_resend", args=[club.slug])
    return client.post(url, {"membership_pk": membership.pk}, follow=True)


@override_settings(MAIL_ENABLED=True)
def test_resend_replaces_older_links(club, club_admin, login):
    user = _pending(club)
    old = issue("welcome", user, club=club)
    old_other = issue("welcome", user, club=None)
    _resend(login(club_admin), club, Membership.objects.get(user=user, club=club))
    assert peek(old, "welcome") is None
    assert peek(old_other, "welcome") is None
    assert OneTimeToken.objects.filter(user=user, used_at__isnull=True).count() == 1
    assert EmailMessage.objects.filter(user=user, kind="welcome").count() == 1


@override_settings(MAIL_ENABLED=False)
def test_resend_email_off(club, club_admin, login):
    user = _pending(club)
    response = _resend(login(club_admin), club, Membership.objects.get(user=user, club=club))
    assert "Use Reset password" in response.content.decode()
    assert not EmailMessage.objects.filter(user=user).exists()
    assert not OneTimeToken.objects.filter(user=user).exists()


@override_settings(MAIL_ENABLED=True)
def test_resend_suppressed_address(club, club_admin, login):
    user = _pending(club, "x@example.invalid")
    response = _resend(login(club_admin), club, Membership.objects.get(user=user, club=club))
    assert "Use Reset password" in response.content.decode()
    assert not EmailMessage.objects.filter(user=user).exists()


@override_settings(MAIL_ENABLED=True)
def test_resend_refused_when_password_set(club, club_admin, player, login):
    response = _resend(login(club_admin), club, Membership.objects.get(user=player, club=club))
    assert "already set a password" in response.content.decode()
    assert not EmailMessage.objects.filter(user=player).exists()


@override_settings(MAIL_ENABLED=True)
def test_resend_other_club_is_404(club, club_b_admin, login):
    user = _pending(club)
    other = Membership.objects.get(user=user, club=club)
    url = reverse("mail:welcome_resend", args=[club_b_admin.memberships.first().club.slug])
    assert login(club_b_admin).post(url, {"membership_pk": other.pk}).status_code == 404


@override_settings(MAIL_ENABLED=True)
def test_resend_player_refused(club, player, login):
    user = _pending(club)
    url = reverse("mail:welcome_resend", args=[club.slug])
    m = Membership.objects.get(user=user, club=club)
    response = login(player).post(url, {"membership_pk": m.pk})
    assert response.status_code in (302, 403, 404)
    assert not EmailMessage.objects.filter(user=user).exists()


def _invite(client, club, link, email="invited@example.com"):
    data = {"email": email, "display_name": "Invited", "character_name": ""}
    if link:
        data["send_welcome_link"] = "on"
    return client.post(reverse("accounts:whitelist", args=[club.slug]), data, follow=True)


def _old_row(club, expires_in, email="old@example.com"):
    user = _pending(club, email, expires=timezone.now() + expires_in)
    user.date_joined = timezone.now() - timedelta(days=7) + expires_in
    user.temporary_password_expires_at = user.date_joined + timedelta(days=7)
    user.save()
    EmailMessage.objects.create(
        user=user, kind="welcome", to_address=email, status="sent", subject="Hi"
    )
    EmailMessage.objects.filter(user=user).update(created=user.date_joined)
    return user


@override_settings(MAIL_ENABLED=True)
def test_invite_by_link_leaves_no_usable_password(club, club_admin, login):
    client = login(club_admin)
    _invite(client, club, link=True)
    user = User.objects.get(email="invited@example.com")
    assert not user.has_usable_password()
    assert user.must_change_password
    assert not EmailMessage.objects.filter(user=user, kind="password_changed").exists()
    assert not client.__class__().login(email=user.email, password="anything")
    html = _page(client, club)
    assert "No password yet" in html
    assert "Link active until" in html
    assert "Temporary password" not in html.replace("Temporary password</a>", "")


@override_settings(MAIL_ENABLED=True)
def test_invite_without_link_shows_temporary_password_badge(club, club_admin, login):
    client = login(club_admin)
    _invite(client, club, link=False)
    assert User.objects.get(email="invited@example.com").has_usable_password()
    assert "Temporary password active" in _page(client, club)


@override_settings(MAIL_ENABLED=False)
def test_invite_link_with_email_off_keeps_password(club, club_admin, login):
    client = login(club_admin)
    response = _invite(client, club, link=True)
    assert "Temporary password shown below" in response.content.decode()
    assert User.objects.get(email="invited@example.com").has_usable_password()
    assert "Temporary password active" in _page(client, club)


@pytest.mark.parametrize("expires_in", [timedelta(days=3), timedelta(days=-1)])
def test_old_link_row_shows_no_temporary_badge(club, club_admin, login, expires_in):
    user = _old_row(club, expires_in)
    assert user.has_usable_password()
    html = _page(login(club_admin), club)
    assert "No password yet" in html
    assert "Temporary password active" not in html
    assert "Temporary password expired" not in html


def test_admin_reset_brings_badge_back_on_old_row(club, club_admin, login):
    user = _old_row(club, timedelta(days=3))
    client = login(club_admin)
    m = Membership.objects.get(user=user, club=club)
    client.post(reverse("accounts:reset_password", args=[club.slug, m.pk]), follow=True)
    assert "Temporary password active" in _page(client, club)


@override_settings(MAIL_ENABLED=True)
def test_shown_password_keeps_badge_after_later_link(club, club_admin, login):
    client = login(club_admin)
    _invite(client, club, link=False)
    user = User.objects.get(email="invited@example.com")
    m = Membership.objects.get(user=user, club=club)
    _resend(client, club, m)
    EmailMessage.objects.filter(user=user).update(created=timezone.now() + timedelta(hours=1))
    assert "Temporary password active" in _page(client, club)


@override_settings(MAIL_ENABLED=True)
def test_bulk_invite_by_link_leaves_no_usable_password(club, club_admin, login):
    client = login(club_admin)
    url = reverse("accounts:whitelist", args=[club.slug])
    data = {"bulk-lines": "solo@example.com", "bulk-role": "player", "bulk-send_welcome_link": "on"}
    client.post(url, data)
    user = User.objects.get(email="solo@example.com")
    assert not user.has_usable_password()
    assert not EmailMessage.objects.filter(user=user, kind="password_changed").exists()
    assert "Temporary password" not in _page(client, club).replace("Temporary password</a>", "")
