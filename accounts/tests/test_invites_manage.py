from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import invites
from accounts.models import JoinRequest, Membership, User, WhitelistEntry
from accounts.passwords import get_or_create_member
from mail.models import EmailMessage

pytestmark = [pytest.mark.django_db, pytest.mark.story("U652")]

HX = {"HTTP_HX_REQUEST": "true"}


def _page(club):
    return reverse("accounts:whitelist", args=[club.slug])


def _url(name, club, kind, pk):
    return reverse(f"accounts:{name}", args=[club.slug, kind, pk])


def _offer(club, admin, email="guest@example.com"):
    User.objects.get_or_create(email=email, defaults={"display_name": "Guest"})[0]
    return invites.offer_by_email(club, email, created_by=admin)


def _account(club, email="new@example.com"):
    membership, _ = get_or_create_member(club, email, "New Person")
    return membership, WhitelistEntry.objects.get(club=club, email=email)


def test_table_lists_both_kinds_with_date_and_status(club, club_admin, login):
    _offer(club, club_admin)
    _account(club)
    body = login(club_admin).get(_page(club)).content.decode()
    assert "guest@example.com" in body and "new@example.com" in body
    assert body.count("Invited</span>") + body.count(">Invited<") >= 2
    assert timezone.now().strftime("%Y") in body


def test_withdrawn_hidden_and_expired_shown_once(club, club_admin, login):
    offer = _offer(club, club_admin)
    JoinRequest.objects.filter(pk=offer.pk).update(expires_at=timezone.now() - timedelta(days=1))
    body = login(club_admin).get(_page(club)).content.decode()
    assert "Expired" in body
    r = login(club_admin).post(_url("invite_resend", club, "offer", offer.pk))
    assert r.status_code == 302
    rows = [x for x in invites.invite_rows(club) if x.email == "guest@example.com"]
    assert len(rows) == 1 and rows[0].status == "invited"
    login(club_admin).post(_url("invite_remove", club, "offer", rows[0].pk), {"confirm": "1"})
    assert "guest@example.com" not in login(club_admin).get(_page(club)).content.decode()


def test_query_count_is_fixed(club, club_admin, login, django_assert_max_num_queries):
    client = login(club_admin)
    _offer(club, club_admin)
    with django_assert_max_num_queries(40) as ctx:
        client.get(_page(club))
    base = len(ctx.captured_queries)
    for i in range(5):
        _offer(club, club_admin, f"g{i}@example.com")
        _account(club, f"n{i}@example.com")
    with django_assert_max_num_queries(base + 1):
        client.get(_page(club))


def test_joined_account_has_no_actions(club, club_admin, login):
    membership, entry = _account(club)
    User.objects.filter(pk=membership.user_id).update(last_login=timezone.now())
    body = login(club_admin).get(_page(club)).content.decode()
    assert "Joined" in body and "Resend" not in body
    r = login(club_admin).post(_url("invite_resend", club, "account", entry.pk))
    assert r.status_code == 302
    r = login(club_admin).post(_url("invite_remove", club, "account", entry.pk), {"confirm": "1"})
    assert Membership.objects.current().filter(pk=membership.pk).exists()


def test_resend_account_queues_welcome(club, club_admin, login):
    membership, entry = _account(club)
    r = login(club_admin).post(_url("invite_resend", club, "account", entry.pk))
    assert r.status_code == 302
    assert EmailMessage.objects.filter(user=membership.user).exists()


def test_resend_offer_extends_and_queues_mail(club, club_admin, login):
    offer = _offer(club, club_admin)
    JoinRequest.objects.filter(pk=offer.pk).update(expires_at=timezone.now() + timedelta(days=1))
    login(club_admin).post(_url("invite_resend", club, "offer", offer.pk))
    offer.refresh_from_db()
    assert offer.expires_at > timezone.now() + timedelta(days=10)
    assert EmailMessage.objects.filter(user__email="guest@example.com").exists()


def test_remove_asks_first(club, club_admin, login):
    offer = _offer(club, club_admin)
    url = _url("invite_remove", club, "offer", offer.pk)
    frag = login(club_admin).post(url, **HX)
    assert frag.status_code == 200 and b"Remove this invite?" in frag.content
    assert b"<html" not in frag.content
    page = login(club_admin).post(url)
    assert page.status_code == 200 and b"<html" in page.content
    offer.refresh_from_db()
    assert offer.status == "pending"


def test_remove_withdraws_offer(club, club_admin, login):
    offer = _offer(club, club_admin)
    login(club_admin).post(_url("invite_remove", club, "offer", offer.pk), {"confirm": "1"})
    offer.refresh_from_db()
    assert offer.status == "withdrawn"


def test_remove_ends_unused_membership(club, club_admin, login):
    membership, entry = _account(club)
    login(club_admin).post(_url("invite_remove", club, "account", entry.pk), {"confirm": "1"})
    membership.refresh_from_db()
    assert membership.deactivated_at is not None
    assert membership.deactivated_reason == "removed"
    assert not membership.is_game_master and not membership.is_club_admin
    assert not WhitelistEntry.objects.filter(pk=entry.pk).exists()


def test_game_master_gets_403(club, club_admin, game_master, login):
    offer = _offer(club, club_admin)
    client = login(game_master)
    assert client.post(_url("invite_resend", club, "offer", offer.pk)).status_code == 403
    assert client.post(_url("invite_remove", club, "offer", offer.pk)).status_code == 403


def test_other_club_and_bad_kind_404(club, club_admin, other_club, login):
    other_club_admin = User.objects.create_user("oadmin@example.com", password="pw")
    Membership.objects.create(user=other_club_admin, club=other_club, is_club_admin=True)
    offer = _offer(club, club_admin)
    client = login(other_club_admin)
    assert client.post(_url("invite_resend", other_club, "offer", offer.pk)).status_code == 404
    assert login(club_admin).post(_url("invite_resend", club, "bogus", offer.pk)).status_code == 404


def test_get_is_405(club, club_admin, login):
    offer = _offer(club, club_admin)
    assert login(club_admin).get(_url("invite_remove", club, "offer", offer.pk)).status_code == 405
