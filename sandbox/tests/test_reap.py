import uuid
from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from accounts.models import Club, Membership, User
from sandbox.models import DemoIpClaim, DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U342")]


def _sandbox(slot, **kwargs):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    Membership.objects.create(user=visitor, club=club)
    return DemoSandbox.objects.create(slot=slot, club=club, visitor=visitor, **kwargs)


def _reap():
    call_command("demo_reap", stdout=StringIO())


def _slots():
    return set(DemoSandbox.objects.values_list("slot", flat=True))


@override_settings(DEMO_MODE=True)
def test_reap_selects_by_state():
    now = timezone.now()
    _sandbox(1, claimed_at=now - timedelta(minutes=70), last_seen_at=now - timedelta(minutes=61))
    _sandbox(2, claimed_at=now - timedelta(hours=25), last_seen_at=now)
    _sandbox(3, claimed_at=now - timedelta(minutes=5), last_seen_at=now)
    _sandbox(4)
    _sandbox(5, claimed_at=now, last_seen_at=now, ended_at=now)
    _reap()
    assert _slots() == {3, 4}
    assert not Club.objects.filter(demo_sandbox__slot=1).exists()


@override_settings(DEMO_MODE=True)
def test_reap_cleans_claims_and_sessions():
    DemoIpClaim.objects.create(ip_hash="a", created_at=timezone.now() - timedelta(hours=49))
    DemoIpClaim.objects.create(ip_hash="b", created_at=timezone.now() - timedelta(hours=1))
    now = timezone.now()
    Session.objects.create(session_key="old", session_data="x", expire_date=now - timedelta(1))
    Session.objects.create(session_key="live", session_data="x", expire_date=now + timedelta(1))
    _reap()
    assert list(DemoIpClaim.objects.values_list("ip_hash", flat=True)) == ["b"]
    assert list(Session.objects.values_list("session_key", flat=True)) == ["live"]


@override_settings(DEMO_MODE=False)
def test_reap_refuses_when_demo_off():
    _sandbox(1, claimed_at=timezone.now(), ended_at=timezone.now())
    with pytest.raises(CommandError):
        _reap()
    assert _slots() == {1}
