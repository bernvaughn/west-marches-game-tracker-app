import datetime
import io
import logging

import pytest
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from accounts.models import Club, ClubTransfer, Membership, User
from core.club_purge import PurgeRefused, _models, _plain, purge_club
from items.models import Item
from ledger.models import LedgerEntry
from mail.jobs import registered_jobs
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U387")]


def _run(*args):
    out = io.StringIO()
    call_command("purge_archived_clubs", *args, stdout=out, stderr=io.StringIO())
    return out.getvalue()


def _ago(days=0, hours=0):
    return timezone.now() - datetime.timedelta(days=days, hours=hours)


@pytest.fixture
def rich():
    call_command("seed_demo", unusable_passwords=True, no_site_admin=True, stdout=io.StringIO())
    return Club.objects.order_by("pk").first()


def _other(member_user=None):
    club = Club.objects.create(name="Other", slug="other")
    owner = User.objects.create_user("other-owner@example.com", password="pw")
    m = Membership.objects.create(user=owner, club=club)
    if member_user is not None:
        m = Membership.objects.create(user=member_user, club=club)
    char = Character.objects.create(club=club, owner=m, name="Keeper")
    Item.objects.create(club=club, name="Keep item")
    return club, char


def _archive(club, **ago):
    Club.objects.filter(pk=club.pk).update(archived_at=_ago(**ago))


def _counts():
    return {m: _plain(m).count() for m in _models()}


def test_dry_run_deletes_nothing(rich):
    _archive(rich, days=40)
    before = _counts()
    out = _run()
    assert rich.slug in out
    assert _counts() == before


@pytest.mark.parametrize(
    ("ago", "gone"),
    [({"days": 29, "hours": 23}, False), ({"days": 30}, True), ({"days": 45}, True)],
)
def test_boundary(ago, gone):
    club, _ = _other()
    _archive(club, **ago)
    _run("--apply")
    assert Club.objects.filter(pk=club.pk).exists() is not gone


def test_not_archived_is_never_deleted():
    club, _ = _other()
    assert "No archived clubs" in _run("--apply")
    assert Club.objects.filter(pk=club.pk).exists()


def test_shared_member_and_other_club_survive(rich):
    shared = User.objects.filter(memberships__club=rich).first()
    other, char = _other(shared)
    ledger_before = LedgerEntry.objects.filter(club=other).count()
    _archive(rich, days=31)
    _run("--apply")
    assert not Club.objects.filter(pk=rich.pk).exists()
    assert User.objects.filter(pk=shared.pk).exists()
    assert Membership.objects.filter(club=other, user=shared).exists()
    assert Character.objects.filter(pk=char.pk).exists()
    assert LedgerEntry.objects.filter(club=other).count() == ledger_before


def test_club_data_is_gone(rich):
    assert _plain(Character).filter(club_id=rich.pk).exists()
    assert _plain(Item).filter(club_id=rich.pk).exists()
    assert _plain(LedgerEntry).filter(club_id=rich.pk).exists()
    _archive(rich, days=31)
    _run("--apply")
    for model in (LedgerEntry, Character, Item):
        assert not _plain(model).filter(club_id=rich.pk).exists()
    connection.check_constraints()


def test_transfer_row_keeps_name():
    club, _ = _other()
    a = User.objects.create_user("a@example.com", password="pw")
    b = User.objects.create_user("b@example.com", password="pw")
    t = ClubTransfer.objects.create(
        club=club, club_name=club.name, club_slug=club.slug, from_owner=a, to_owner=b, created_by=a
    )
    _archive(club, days=31)
    _run("--apply")
    t = _plain(ClubTransfer).get(pk=t.pk)
    assert t.club_id is None
    assert t.club_name == "Other"


def test_second_run_is_safe():
    club, _ = _other()
    _archive(club, days=31)
    _run("--apply")
    assert "No archived clubs" in _run("--apply")


def test_purge_club_refuses_unsafe_clubs():
    club, _ = _other()
    with pytest.raises(PurgeRefused):
        purge_club(club)
    _archive(club, days=5)
    with pytest.raises(PurgeRefused):
        purge_club(Club.objects.get(pk=club.pk))
    assert Club.objects.filter(pk=club.pk).exists()


def test_purge_club_refuses_sandbox_club():
    from sandbox.models import DemoSandbox

    club, _ = _other()
    visitor = User.objects.create_user("v@example.com", password="pw")
    DemoSandbox.objects.create(slot=1, club=club, visitor=visitor)
    _archive(club, days=31)
    with pytest.raises(PurgeRefused):
        purge_club(Club.objects.get(pk=club.pk))


def test_job_is_registered_and_deletes():
    jobs = dict(registered_jobs())
    assert "purge_archived_clubs" in jobs
    club, _ = _other()
    _archive(club, days=31)
    jobs["purge_archived_clubs"]()
    assert not Club.objects.filter(pk=club.pk).exists()


def test_log_names_the_club(caplog):
    club, _ = _other()
    _archive(club, days=31)
    with caplog.at_level(logging.WARNING, logger="accounts"):
        _run("--apply")
    assert "other" in caplog.text
