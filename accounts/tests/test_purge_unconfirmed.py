import io
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import Club, JoinRequest, Membership, User
from mail.jobs import registered_jobs
from mail.models import OneTimeToken

pytestmark = [pytest.mark.django_db, pytest.mark.story("U589")]


def _run(*args):
    out, err = io.StringIO(), io.StringIO()
    call_command("purge_unconfirmed_accounts", *args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


def _user(email, days=None, **extra):
    user = User.objects.create_user(email, password="pw", **extra)
    if days is not None:
        user.email_unconfirmed_since = timezone.now() - timedelta(days=days)
        user.save(update_fields=["email_unconfirmed_since"])
    return user


@pytest.fixture
def club():
    return Club.objects.create(name="Home", slug="home")


def test_dry_run_deletes_nothing(club):
    _user("old@example.com", 8)
    out, _ = _run()
    assert "Would delete old@example.com" in out
    assert "1 unconfirmed accounts are due" in out
    assert User.objects.filter(email="old@example.com").exists()


def test_none_due():
    out, _ = _run("--apply")
    assert "No unconfirmed accounts are due." in out


def test_apply_deletes_user_and_cascades(club):
    user = _user("old@example.com", 8)
    JoinRequest.objects.create(club=club, user=user)
    OneTimeToken.objects.create(
        purpose="join_confirm",
        user=user,
        token_hash="h" * 64,
        expires_at=timezone.now() + timedelta(hours=1),
    )
    out, _ = _run("--apply")
    assert "Deleted 1 of 1 unconfirmed accounts." in out
    assert not User.objects.filter(email="old@example.com").exists()
    assert not JoinRequest.objects.exists()
    assert not OneTimeToken.objects.exists()


def test_keeps_everyone_else(club):
    _user("confirmed@example.com")
    _user("young@example.com", 6)
    member = _user("member@example.com", 30)
    Membership.objects.create(user=member, club=club)
    _user("staff@example.com", 30, is_staff=True)
    _user("super@example.com", 30, is_superuser=True)
    out, _ = _run("--apply")
    assert "No unconfirmed accounts are due." in out
    assert User.objects.count() == 5


def test_protected_user_is_skipped_and_run_continues(club):
    owner = _user("owner@example.com", 9)
    club.owner = owner
    club.save()
    _user("plain@example.com", 9)
    out, err = _run("--apply")
    assert "Skipped owner@example.com" in err
    assert "Deleted 1 of 2 unconfirmed accounts." in out
    assert User.objects.filter(email="owner@example.com").exists()
    assert not User.objects.filter(email="plain@example.com").exists()


def test_job_runner_runs_it():
    _user("old@example.com", 8)
    dict(registered_jobs())["purge_unconfirmed_accounts"]()
    assert not User.objects.filter(email="old@example.com").exists()


@pytest.mark.story("U950")
def test_apply_deletes_old_account_after_refused_offer(club):
    from accounts import invites
    from accounts.invites import InviteError

    admin = _user("admin@example.com")
    old = _user("old@example.com", days=8)
    with pytest.raises(InviteError):
        invites.offer_by_email(club, old.email, created_by=admin)
    _run("--apply")
    assert not User.objects.filter(pk=old.pk).exists()
    assert User.objects.filter(pk=admin.pk).exists()
