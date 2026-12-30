"""Confirm a join request from a second browser."""

from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse

from accounts import invites
from accounts.models import PasswordHistory
from accounts.signals import EMAIL_RESET
from accounts.tests import test_join_confirm as signup

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2388")]


@pytest.fixture(autouse=True)
def setup_mail(settings):
    settings.MAIL_ENABLED = True
    settings.CACHES = signup.CACHE
    cache.clear()


@pytest.fixture
def link(club, club_admin):
    return invites.create_link(club, created_by=club_admin, auto_approve=True)


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"new_password1": "Fresh5678!x", "new_password2": "Mismatch5678!x"},
        {"new_password1": "weak", "new_password2": "weak"},
        {"new_password1": "Abcd1234!", "new_password2": "Abcd1234!"},
    ],
)
def test_invalid_post_cannot_confirm(link, data):
    _, user = signup.sign_up_only(link)
    path = signup.confirm_path_from_mail()
    other = Client()
    response = other.post(path, data)
    user.refresh_from_db()
    assert user.email_unconfirmed_since is not None
    assert signup._token(user).used_at is None
    assert response.status_code == 200
    assert response.context["form"].errors
    assert not link.club.memberships.filter(user=user).exists()
    assert not invites.pending_for_club(link.club).exists()
    assert "_auth_user_id" not in other.session
    assert signup.press_confirm(path, other).status_code == 302


def test_form_only_in_other_browser(link):
    browser, user = signup.sign_up_only(link)
    path = signup.confirm_path_from_mail()
    page = Client().get(path)
    assert b'name="new_password1"' in page.content
    assert b'name="new_password2"' in page.content
    assert b"Your old password will stop working" in page.content
    assert signup._token(user).used_at is None
    assert not invites.pending_for_club(link.club).exists()
    assert b"new_password1" not in browser.get(path).content
    assert browser.post(path).status_code == 302
    assert browser.session["_auth_user_id"] == str(user.pk)
    user.refresh_from_db()
    assert user.check_password("Abcd1234!")


def test_new_password_replaces_signup_credentials(link, django_capture_on_commit_callbacks):
    stranger, user = signup.sign_up_only(link)
    stranger.force_login(user)
    history = PasswordHistory.objects.filter(user=user)
    before = history.count()
    other = Client()
    with (
        patch("agent_access.revocation.revoke_all_for_user") as revoke,
        django_capture_on_commit_callbacks(execute=True),
    ):
        response = signup.press_confirm(signup.confirm_path_from_mail(), other)
    revoke.assert_called_once_with(user, EMAIL_RESET)
    assert response.url == reverse("club_home", args=[link.club.slug])
    assert other.session["_auth_user_id"] == str(user.pk)
    assert link.club.memberships.filter(user=user).exists()
    user.refresh_from_db()
    assert user.email_unconfirmed_since is None
    assert signup._token(user).used_at is not None
    assert history.count() == before + 1
    assert not user.check_password("Abcd1234!")
    assert user.check_password(signup.NEW_PASSWORD["new_password1"])
    assert stranger.get(response.url).wsgi_request.user.is_anonymous


def test_manual_request_becomes_visible_after_save(club, club_admin):
    link = invites.create_link(club, created_by=club_admin)
    _, user = signup.sign_up_only(link)
    path = signup.confirm_path_from_mail()
    other = Client()
    other.get(path)
    assert not invites.pending_for_club(club).exists()
    assert other.post(path).status_code == 200
    assert not invites.pending_for_club(club).exists()
    response = signup.press_confirm(path, other)
    assert response.url == reverse("join", args=[link.token])
    assert invites.pending_for_club(club).filter(user=user).exists()
