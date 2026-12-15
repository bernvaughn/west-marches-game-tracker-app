import uuid

import pytest
from django.db import connection
from django.test import override_settings

from accounts.models import Club, Membership, User
from sandbox.models import DemoSandbox
from sandbox.purge import PurgeRefused, _models, _plain, collect_rows, purge_sandbox
from sandbox.seeding import prepare_spare

pytestmark = [pytest.mark.django_db, pytest.mark.story("U342")]


def _sandbox(slot):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    Membership.objects.create(user=visitor, club=club)
    return DemoSandbox.objects.create(slot=slot, club=club, visitor=visitor)


def _counts():
    return {m: _plain(m).count() for m in _models()}


def _own(sandbox):
    user_ids = set(
        _plain(Membership).filter(club_id=sandbox.club_id).values_list("user_id", flat=True)
    )
    user_ids.add(sandbox.visitor_id)
    return collect_rows(Club.objects.get(pk=sandbox.club_id), user_ids)


@override_settings(DEMO_MODE=True)
def test_purge_removes_only_its_own_rows():
    before = _counts()
    a = prepare_spare()
    b = prepare_spare()
    own_a = _own(a)
    own_b = _own(b)
    assert own_a and own_b
    purge_sandbox(a)
    after = _counts()
    for model in before:
        assert after[model] == before[model] + len(own_b.get(model, ()))
    assert _own(b) == own_b
    assert not Club.objects.filter(pk=a.club_id).exists()
    connection.check_constraints()


@override_settings(DEMO_MODE=True)
def test_purge_deletes_append_only_rows():
    a = prepare_spare()
    rows = _own(a)
    append_only = [m for m in rows if m._meta.model_name in {"ledgerentry", "downtimepointentry"}]
    assert append_only or len(rows) > 10
    purge_sandbox(a)
    for model, pks in rows.items():
        assert not _plain(model).filter(pk__in=pks).exists()


@override_settings(DEMO_MODE=False)
def test_refuses_when_demo_off():
    sandbox = _sandbox(1)
    with pytest.raises(PurgeRefused):
        purge_sandbox(sandbox)
    assert Club.objects.filter(pk=sandbox.club_id).exists()


@override_settings(DEMO_MODE=True)
def test_refuses_without_sandbox_row():
    sandbox = _sandbox(1)
    ghost = DemoSandbox(pk=sandbox.pk + 100, slot=2, club_id=sandbox.club_id)
    with pytest.raises(PurgeRefused):
        purge_sandbox(ghost)
    club = Club.objects.create(name="Real", slug="real-club")
    ghost2 = DemoSandbox(pk=sandbox.pk, slot=3, club_id=club.pk)
    with pytest.raises(PurgeRefused):
        purge_sandbox(ghost2)
    assert Club.objects.filter(pk=club.pk).exists()


@override_settings(DEMO_MODE=True)
def test_refuses_shared_or_staff_user():
    sandbox = _sandbox(1)
    other = Club.objects.create(name="Other", slug="other-club")
    Membership.objects.create(user=sandbox.visitor, club=other)
    with pytest.raises(PurgeRefused):
        purge_sandbox(sandbox)
    Membership.objects.filter(club=other).delete()
    User.objects.filter(pk=sandbox.visitor_id).update(is_staff=True)
    with pytest.raises(PurgeRefused):
        purge_sandbox(sandbox)
    assert DemoSandbox.objects.filter(pk=sandbox.pk).exists()
