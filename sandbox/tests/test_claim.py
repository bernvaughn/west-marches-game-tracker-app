import uuid
from datetime import timedelta

import pytest
from django.contrib.sessions.models import Session
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, User
from sandbox.claim import hash_ip
from sandbox.models import DemoIpClaim, DemoSandbox

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def demo_on():
    with override_settings(DEMO_MODE=True):
        yield


def _spare(slot, **kwargs):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    return DemoSandbox.objects.create(slot=slot, club=club, visitor=visitor, **kwargs)


def _client(ip):
    return Client(REMOTE_ADDR=ip)


def _start(client):
    return client.post(reverse("sandbox:start"))


def _state():
    return (
        DemoSandbox.objects.filter(claimed_at__isnull=False).count(),
        DemoIpClaim.objects.count(),
        Session.objects.count(),
    )


@pytest.mark.story("U340")
def test_claim_logs_in_and_redirects():
    spare = _spare(1)
    client = _client("10.0.0.1")
    response = _start(client)
    assert response.status_code == 302
    assert response.url == reverse("characters:create", kwargs={"club_slug": spare.club.slug})
    spare.refresh_from_db()
    assert spare.claimed_at is not None
    assert spare.last_seen_at is not None
    assert spare.ip_hash == hash_ip("10.0.0.1")
    assert "10.0.0.1" not in spare.ip_hash
    assert DemoIpClaim.objects.count() == 1
    assert client.session["_auth_user_id"] == str(spare.visitor_id)


@pytest.mark.story("U340")
def test_second_start_returns_existing():
    spare = _spare(1)
    _spare(2)
    client = _client("10.0.0.1")
    first = _start(client)
    second = _start(client)
    assert second.url == first.url
    assert DemoSandbox.objects.filter(claimed_at__isnull=False).count() == 1
    assert DemoIpClaim.objects.count() == 1
    landing = client.get(reverse("sandbox:landing"))
    assert b"Continue your demo" in landing.content
    assert spare.club.slug.encode() in landing.content


@pytest.mark.story("U341")
def test_full_answers_503_and_writes_nothing():
    _spare(1, claimed_at=timezone.now(), last_seen_at=timezone.now())
    before = _state()
    response = _start(_client("10.0.0.1"))
    assert response.status_code == 503
    assert response["Retry-After"]
    assert "sandbox/full.html" in [t.name for t in response.templates]
    assert _state() == before


@pytest.mark.story("U341")
def test_no_spares_at_all_is_full():
    response = _start(_client("10.0.0.1"))
    assert response.status_code == 503
    assert DemoIpClaim.objects.count() == 0


@pytest.mark.story("U341")
def test_ip_limit():
    for slot in range(1, 6):
        _spare(slot)
    for _ in range(3):
        assert _start(_client("10.0.0.1")).status_code == 302
    before = _state()
    response = _start(_client("10.0.0.1"))
    assert response.status_code == 429
    assert int(response["Retry-After"]) >= 60
    assert _state() == before
    assert _start(_client("10.0.0.2")).status_code == 302


@pytest.mark.story("U341")
def test_old_claims_do_not_count():
    _spare(1)
    old = timezone.now() - timedelta(hours=25)
    for _ in range(3):
        DemoIpClaim.objects.create(ip_hash=hash_ip("10.0.0.1"), created_at=old)
    assert _start(_client("10.0.0.1")).status_code == 302


@pytest.mark.story("U340")
def test_landing_has_start_form():
    response = _client("10.0.0.1").get(reverse("sandbox:landing"))
    assert response.status_code == 200
    assert b"csrfmiddlewaretoken" in response.content
    assert reverse("sandbox:start").encode() in response.content


@pytest.mark.story("U340")
def test_start_rejects_get():
    assert _client("10.0.0.1").get(reverse("sandbox:start")).status_code == 405


@pytest.mark.story("U340")
def test_start_needs_csrf_token():
    _spare(1)
    client = Client(enforce_csrf_checks=True, REMOTE_ADDR="10.0.0.1")
    assert client.post(reverse("sandbox:start")).status_code == 403
    assert DemoIpClaim.objects.count() == 0


@pytest.mark.story("U340")
@override_settings(DEMO_MODE=False)
def test_404_when_demo_mode_off():
    client = _client("10.0.0.1")
    for url in (reverse("sandbox:landing"), reverse("sandbox:start")):
        assert client.get(url).status_code == 404
        assert client.post(url).status_code == 404
