"""Club admins get one email when a join request becomes visible (story U1361)."""

from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from accounts import invites
from accounts.models import Membership, User
from accounts.tests.test_join_confirm import (
    CACHE,
    confirm_path_from_mail,
    press_confirm,
    sign_up,
)
from mail.models import EmailMessage, EmailPreference

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1361")]


@pytest.fixture(autouse=True)
def _setup():
    with override_settings(MAIL_ENABLED=True, CACHES=CACHE):
        cache.clear()
        yield


@pytest.fixture
def link(club, club_admin):
    return invites.create_link(club, created_by=club_admin)


@pytest.fixture
def auto_link(club, club_admin):
    return invites.create_link(club, created_by=club_admin, auto_approve=True)


@pytest.fixture
def second_admin(club):
    user = User.objects.create_user("admin2@example.com", password="pw", display_name="Admin Two")
    Membership.objects.create(club=club, user=user, is_club_admin=True)
    return user


def sent():
    return EmailMessage.objects.filter(kind="join_request")


def test_confirm_emails_each_admin_once(club, link, club_admin, second_admin, game_master, player):
    sign_up(link)
    assert not sent().exists()
    press_confirm(confirm_path_from_mail())
    assert sorted(sent().values_list("to_address", flat=True)) == sorted(
        [club_admin.email, second_admin.email]
    )
    msg = sent().filter(to_address=club_admin.email).get()
    waiting = "http://testserver" + reverse("invites:requests", args=[club.slug])
    assert msg.subject == f"Newbie asked to join {club.name}"
    for body in (msg.payload.text, msg.payload.html):
        assert "Newbie" in body
        assert club.name in body
        assert waiting in body


def test_admin_who_opted_out_gets_none(club, link, club_admin, second_admin):
    membership = Membership.objects.get(club=club, user=club_admin)
    EmailPreference.objects.create(membership=membership, kind="notice", enabled=False)
    sign_up(link)
    press_confirm(confirm_path_from_mail())
    assert list(sent().values_list("to_address", flat=True)) == [second_admin.email]


def test_auto_approval_sends_none(club, auto_link):
    sign_up(auto_link)
    press_confirm(confirm_path_from_mail())
    assert not sent().exists()


def test_full_plan_on_auto_link_still_emails(club, auto_link, club_admin):
    from accounts.tests.test_invites_service import fill_members, free_club

    free_club(club)
    fill_members(club, 20)
    sign_up(auto_link)
    press_confirm(confirm_path_from_mail())
    assert sent().filter(to_address=club_admin.email).count() == 1


def test_confirmed_account_asking_sends_one_email(club, link, club_admin, login):
    user = User.objects.create_user("known@example.com", password="pw", display_name="Known")
    client = login(user)
    client.post(reverse("join", args=[link.token]))
    client.post(reverse("join", args=[link.token]))
    assert sent().filter(to_address=club_admin.email).count() == 1


def test_confirmed_account_on_auto_link_sends_none(club, auto_link, login):
    user = User.objects.create_user("known@example.com", password="pw", display_name="Known")
    login(user).post(reverse("join", args=[auto_link.token]))
    assert not sent().exists()


def test_unsubscribe_link_turns_off_notice(club, link, club_admin):
    import re

    sign_up(link)
    press_confirm(confirm_path_from_mail())
    msg = sent().get(to_address=club_admin.email)
    path = re.search(r"/mail/unsubscribe/[^/\s]+/", msg.payload.text).group(0)
    from django.test import Client

    Client().post(path)
    membership = Membership.objects.get(club=club, user=club_admin)
    assert EmailPreference.objects.filter(
        membership=membership, kind="notice", enabled=False
    ).exists()


def test_queue_failure_does_not_break_confirm(club, link):
    sign_up(link)
    with patch("accounts.join_confirm.queue_email", side_effect=RuntimeError("boom")):
        response = press_confirm(confirm_path_from_mail())
    assert response.status_code in (200, 302)
    assert invites.pending_for_club(club).count() == 1
