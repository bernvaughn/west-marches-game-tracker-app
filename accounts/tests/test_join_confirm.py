"""A new account confirms its email before club admins see the request (story U585)."""

import re
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import JoinRequest, User
from mail import tokens
from mail.models import EmailMessage, OneTimeToken

pytestmark = [pytest.mark.django_db, pytest.mark.story("U585")]

CACHE = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "join-confirm-tests",
    }
}


@pytest.fixture(autouse=True)
def _setup():
    with override_settings(MAIL_ENABLED=True, CACHES=CACHE):
        cache.clear()
        yield


@pytest.fixture
def link(club, club_admin):
    return invites.create_link(club, created_by=club_admin)


def sign_up(link, email="newbie@example.com"):
    client = Client()
    response = client.post(
        reverse("join_new_account", args=[link.token]),
        {
            "email": email,
            "display_name": "Newbie",
            "password1": "Abcd1234!",
            "password2": "Abcd1234!",
        },
    )
    assert response.status_code == 302
    user = User.objects.get(email=email)
    client.force_login(user)
    return client, user


def confirm_path_from_mail():
    msg = EmailMessage.objects.filter(kind="join_confirm").latest("pk")
    return re.search(r"/join/confirm/[^/\s]+/", msg.payload.text).group(0)


NEW_PASSWORD = {"new_password1": "Fresh5678!x", "new_password2": "Fresh5678!x"}


def press_confirm(path, client=None):
    return (client or Client()).post(path, NEW_PASSWORD)


def join_page(client, link):
    return client.get(reverse("join", args=[link.token])).content.decode()


def test_sign_up_sends_email_and_shows_check_your_email(club, link):
    client, user = sign_up(link)
    assert user.email_unconfirmed_since is not None
    assert EmailMessage.objects.filter(kind="join_confirm", to_address=user.email).count() == 1
    body = join_page(client, link)
    assert "Check your email" in body
    assert "Send it again" in body


def test_request_hidden_until_confirmed(club, link, club_admin_client):
    client, user = sign_up(link)
    assert invites.pending_for_club(club).count() == 0
    page = club_admin_client.get(reverse("invites:requests", args=[club.slug]))
    assert user.display_name not in page.content.decode()

    response = press_confirm(confirm_path_from_mail())
    assert response.url == reverse("join", args=[link.token])
    assert invites.pending_for_club(club).count() == 1
    page = club_admin_client.get(reverse("invites:requests", args=[club.slug]))
    assert user.display_name in page.content.decode()


def test_confirm_works_once_and_signs_in(link):
    client, user = sign_up(link)
    path = confirm_path_from_mail()
    anon = Client()
    assert press_confirm(path, anon).status_code == 302
    assert anon.session["_auth_user_id"] == str(user.pk)
    assert "This link no longer works" in anon.get(path).content.decode()


def test_expired_link_shows_dead_text(link):
    client, user = sign_up(link)
    path = confirm_path_from_mail()
    OneTimeToken.objects.filter(user=user).update(expires_at=timezone.now() - timedelta(minutes=1))
    body = Client().get(path).content.decode()
    assert "This link no longer works" in body
    user.refresh_from_db()
    assert user.email_unconfirmed_since is not None


def test_resend_replaces_link_and_is_limited(link):
    client, user = sign_up(link)
    old = confirm_path_from_mail()
    url = reverse("join_resend", args=[link.token])
    assert client.get(url).status_code == 405
    for _ in range(3):
        assert client.post(url).status_code == 302
    assert client.post(url).status_code == 429
    assert EmailMessage.objects.filter(kind="join_confirm").count() == 4
    assert "This link no longer works" in Client().get(old).content.decode()
    assert press_confirm(confirm_path_from_mail()).status_code == 302


def test_resend_after_confirm_sends_nothing(link):
    client, user = sign_up(link)
    press_confirm(confirm_path_from_mail())
    client.post(reverse("join_resend", args=[link.token]))
    assert EmailMessage.objects.filter(kind="join_confirm").count() == 1


def test_resend_signed_out_goes_to_login(link):
    response = Client().post(reverse("join_resend", args=[link.token]))
    assert response.status_code == 302
    assert reverse("login") in response.url


def test_existing_account_has_no_confirm_step(club, link, login):
    user = User.objects.create_user("old@example.com", password="Abcd1234!", display_name="Old")
    client = login(user)
    client.post(reverse("join", args=[link.token]))
    assert user.email_unconfirmed_since is None
    assert EmailMessage.objects.filter(kind="join_confirm").count() == 0
    body = join_page(client, link)
    assert "Check your email" not in body
    assert invites.pending_for_club(club).count() == 1


@override_settings(MAIL_ENABLED=False)
def test_email_off_shows_failure_text(link):
    client, user = sign_up(link)
    response = client.post(reverse("join_resend", args=[link.token]), follow=True)
    assert "We could not send the email" in response.content.decode()


def test_offer_and_approve_refuse_unconfirmed(club, link, club_admin):
    client, user = sign_up(link)
    with pytest.raises(invites.InviteError, match="has not confirmed"):
        invites.offer_by_email(club, user.email, created_by=club_admin)
    jr = JoinRequest.objects.get(user=user)
    with pytest.raises(invites.InviteError, match="has not confirmed"):
        invites.approve(jr, by=club_admin)


def test_token_extra_holds_link(link):
    client, user = sign_up(link)
    tok = OneTimeToken.objects.get(user=user, purpose="join_confirm")
    assert tok.extra["link"] == link.token
    assert tokens is not None


def _token(user):
    return OneTimeToken.objects.get(user=user, purpose="join_confirm")


@pytest.mark.story("U951")
def test_get_shows_button_and_changes_nothing(club, link):
    client, user = sign_up(link)
    path = confirm_path_from_mail()
    for _ in range(2):
        response = Client().get(path)
        body = response.content.decode()
        assert "Confirm my email" in body
        assert "csrfmiddlewaretoken" in body
        assert "Email confirmed" not in body
        assert "no-store" in response["Cache-Control"]
        assert "private" in response["Cache-Control"]
    assert _token(user).used_at is None
    user.refresh_from_db()
    assert user.email_unconfirmed_since is not None
    assert invites.pending_for_club(club).count() == 0


@pytest.mark.story("U951")
def test_post_confirms_and_uses_token(link):
    client, user = sign_up(link)
    anon = Client()
    response = press_confirm(confirm_path_from_mail(), anon)
    assert response.url == reverse("join", args=[link.token])
    assert "no-store" in response["Cache-Control"]
    user.refresh_from_db()
    assert user.email_unconfirmed_since is None
    assert _token(user).used_at is not None
    assert anon.session["_auth_user_id"] == str(user.pk)


@pytest.mark.story("U951")
def test_used_link_is_dead_on_get_and_post(link):
    client, user = sign_up(link)
    path = confirm_path_from_mail()
    press_confirm(path)
    join_url = reverse("join", args=[link.token])
    for response in (Client().get(path), press_confirm(path)):
        body = response.content.decode()
        assert "This link no longer works" in body
        assert join_url in body


@pytest.mark.story("U951")
def test_expired_link_is_dead_on_get_and_post(link):
    client, user = sign_up(link)
    path = confirm_path_from_mail()
    OneTimeToken.objects.filter(user=user).update(expires_at=timezone.now() - timedelta(minutes=1))
    for response in (Client().get(path), press_confirm(path)):
        assert "This link no longer works" in response.content.decode()
    user.refresh_from_db()
    assert user.email_unconfirmed_since is not None


@pytest.mark.story("U951")
def test_post_needs_csrf_token(link):
    client, user = sign_up(link)
    path = confirm_path_from_mail()
    strict = Client(enforce_csrf_checks=True)
    assert strict.post(path, NEW_PASSWORD).status_code == 403
    user.refresh_from_db()
    assert user.email_unconfirmed_since is not None
    page = strict.get(path).content.decode()
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page).group(1)
    response = strict.post(path, {**NEW_PASSWORD, "csrfmiddlewaretoken": csrf})
    assert response.url == reverse("join", args=[link.token])


@pytest.fixture
def auto_link(club, club_admin):
    return invites.create_link(club, created_by=club_admin, auto_approve=True)


@pytest.mark.story("U926")
def test_confirm_on_auto_link_makes_a_player(club, auto_link):
    client, user = sign_up(auto_link)
    path = confirm_path_from_mail()
    assert client.get(path).status_code == 200
    assert not club.memberships.filter(user=user).exists()
    response = press_confirm(path)
    assert response.url == reverse("club_home", args=[club.slug])
    assert club.memberships.filter(user=user, is_game_master=False, is_club_admin=False).exists()
    assert EmailMessage.objects.filter(kind="join_approved", user=user).count() == 0


@pytest.mark.story("U926")
def test_signed_in_confirmed_person_joins_auto_link(club, auto_link, login):
    user = User.objects.create_user("old2@example.com", password="Abcd1234!", display_name="Old")
    response = login(user).post(reverse("join", args=[auto_link.token]))
    assert response.status_code == 302
    assert response.url == reverse("club_home", args=[club.slug])
    assert club.memberships.filter(user=user).exists()
    assert EmailMessage.objects.filter(kind="join_approved", user=user).count() == 1


@pytest.mark.story("U926")
def test_plan_full_keeps_request_pending(club, club_admin, auto_link, login):
    from accounts.tests.test_invites_service import fill_members, free_club

    free_club(club)
    fill_members(club, 20)
    user = User.objects.create_user("late@example.com", password="Abcd1234!", display_name="Late")
    response = login(user).post(reverse("join", args=[auto_link.token]))
    assert response.url == reverse("join", args=[auto_link.token])
    assert invites.pending_for_club(club).count() == 1
    assert not club.memberships.filter(user=user).exists()


@pytest.mark.story("U959")
def test_new_person_confirms_signs_in_and_sees_waiting_state(club, link):
    client, user = sign_up(link, "walk@example.com")
    client.logout()
    path = confirm_path_from_mail()
    press_confirm(path, client)
    assert client.session["_auth_user_id"] == str(user.pk)
    client.logout()
    response = client.post(
        reverse("login"), {"username": user.email, "password": NEW_PASSWORD["new_password1"]}
    )
    assert response.status_code == 302
    body = join_page(client, link)
    assert "Check your email" not in body
    assert "Send it again" not in body


def sign_up_only(link, email="newbie@example.com"):
    """Post the sign-up form and nothing else: the client is not signed in."""
    client = Client()
    response = client.post(
        reverse("join_new_account", args=[link.token]),
        {
            "email": email,
            "display_name": "Newbie",
            "password1": "Abcd1234!",
            "password2": "Abcd1234!",
        },
    )
    assert response.status_code == 302
    return client, User.objects.get(email=email)


@pytest.mark.story("U1365")
def test_same_browser_confirm_signs_in_and_join_page_says_waiting(link):
    client, user = sign_up_only(link)
    response = client.post(confirm_path_from_mail())
    assert response.status_code == 302
    assert response.url == reverse("join", args=[link.token])
    assert client.session["_auth_user_id"] == str(user.pk)
    assert "Your request is waiting" in client.get(response.url).content.decode()


@pytest.mark.story("U1365")
def test_same_browser_auto_link_goes_to_club_home_without_email(club, club_admin):
    auto = invites.create_link(club, created_by=club_admin, auto_approve=True)
    client, user = sign_up_only(auto)
    response = client.post(confirm_path_from_mail())
    assert response.url == reverse("club_home", args=[club.slug])
    assert client.session["_auth_user_id"] == str(user.pk)
    assert not EmailMessage.objects.filter(kind="join_approved").exists()


@pytest.mark.story("U1365")
def test_other_browser_signs_in_and_skips_approval_email(club, auto_link):
    _, user = sign_up_only(auto_link)
    other = Client()
    response = press_confirm(confirm_path_from_mail(), other)
    assert response.url == reverse("club_home", args=[club.slug])
    assert other.session["_auth_user_id"] == str(user.pk)
    assert not EmailMessage.objects.filter(kind="join_approved").exists()


@pytest.mark.story("U1365")
def test_inactive_user_is_not_signed_in(link):
    client, user = sign_up_only(link)
    User.objects.filter(pk=user.pk).update(is_active=False)
    press_confirm(confirm_path_from_mail(), client)
    assert "_auth_user_id" not in client.session


@pytest.mark.story("U1365")
def test_marker_for_another_user_signs_nobody_in(link):
    client, _user = sign_up_only(link)
    session = client.session
    session["join_signup_user"] = 999999
    session.save()
    client.post(confirm_path_from_mail())
    assert "_auth_user_id" not in client.session


@pytest.mark.story("U1365")
def test_browser_signed_in_as_another_account_is_not_swapped(link, player):
    client, user = sign_up_only(link)
    client.force_login(player)
    path = confirm_path_from_mail()
    assert b"new_password1" in client.get(path).content
    response = press_confirm(path, client)
    assert b"Email confirmed" in response.content
    assert client.session["_auth_user_id"] == str(player.pk)
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD["new_password1"])


def sign_up_signed_out(link, email="newbie@example.com"):
    client = Client()
    client.post(
        reverse("join_new_account", args=[link.token]),
        {
            "email": email,
            "display_name": "Newbie",
            "password1": "Abcd1234!",
            "password2": "Abcd1234!",
        },
    )
    return client


@pytest.mark.story("U234102")
def test_check_email_page_has_send_again_button(link):
    client = sign_up_signed_out(link)
    body = client.get(reverse("join_check_email", args=[link.token])).content.decode()
    assert "Send the email again" in body
    assert reverse("join_resend", args=[link.token]) in body


@pytest.mark.story("U234102")
def test_send_again_signed_out_sends_new_email(link):
    client = sign_up_signed_out(link)
    response = client.post(reverse("join_resend", args=[link.token]), follow=True)
    assert response.redirect_chain[-1][0] == reverse("join_check_email", args=[link.token])
    assert "We sent a new email to newbie@example.com." in response.content.decode()
    assert EmailMessage.objects.filter(kind="join_confirm").count() == 2


@pytest.mark.story("U234102")
def test_send_again_for_taken_address_looks_the_same(link, player):
    client = Client()
    client.post(
        reverse("join_new_account", args=[link.token]),
        {
            "email": player.email,
            "display_name": "Other",
            "password1": "Abcd1234!",
            "password2": "Abcd1234!",
        },
    )
    count = User.objects.count()
    response = client.post(reverse("join_resend", args=[link.token]), follow=True)
    assert User.objects.count() == count
    assert f"We sent a new email to {player.email}." in response.content.decode()


@pytest.mark.story("U234102")
def test_send_again_signed_out_is_limited(link):
    client = sign_up_signed_out(link)
    url = reverse("join_resend", args=[link.token])
    with patch("accounts.ratelimit.time.time", return_value=1_000_000.0):
        for _ in range(3):
            assert client.post(url).status_code == 302
        response = client.post(url)
    assert response.status_code == 429
    assert "Too many attempts" in response.content.decode()
