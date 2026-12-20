import time
import uuid

import pytest
from django.test import Client, override_settings
from django.urls import reverse

from accounts import ratelimit
from accounts.models import Club, User
from sandbox import middleware_limits
from sandbox.models import DemoSandbox

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def demo_on():
    caches = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": uuid.uuid4().hex,
        }
    }
    with override_settings(DEMO_MODE=True, CACHES=caches):
        from django.core.cache import cache

        cache.clear()
        yield


def _claimed(slot=1, **kwargs):
    from django.utils import timezone

    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    return DemoSandbox.objects.create(
        slot=slot, club=club, visitor=visitor, claimed_at=timezone.now(), **kwargs
    )


def _logged_in(sandbox, ip="10.0.0.1"):
    client = Client(REMOTE_ADDR=ip)
    client.force_login(sandbox.visitor)
    return client


@pytest.mark.story("U347")
def test_demo_off_does_nothing():
    from django.core.cache import cache

    with override_settings(DEMO_MODE=False, DEMO_REQUESTS_PER_MINUTE=1, DEMO_MAX_BODY_BYTES=1):
        client = Client(REMOTE_ADDR="10.0.0.9")
        for _ in range(4):
            assert client.get(reverse("sandbox:landing")).status_code != 429
        assert client.post("/x/", data="abc", content_type="text/plain").status_code != 413
    assert not [k for k in getattr(cache, "_cache", {}) if "demo" in k]


@pytest.mark.story("U347")
def test_body_cap():
    with override_settings(DEMO_MAX_BODY_BYTES=10):
        client = Client(REMOTE_ADDR="10.0.0.2")
        big = client.post("/x/", data="a" * 11, content_type="text/plain")
        assert big.status_code == 413
        ok = client.post("/x/", data="a" * 10, content_type="text/plain")
        assert ok.status_code != 413


@pytest.fixture
def steady_clock(monkeypatch):
    """Hold time.time() at 30 s into a minute, at noon UTC.

    The limits count in fixed minute buckets and the byte budget per UTC day.
    On the real clock, a minute or a day can end between two requests of one
    test. The later request then starts a fresh count, and the test fails.
    """
    now = (time.time() // 86400) * 86400 + 12 * 3600 + 30
    monkeypatch.setattr(time, "time", lambda: now)
    return now


@pytest.mark.story("U347")
def test_per_ip_limit(monkeypatch, steady_clock):
    with override_settings(DEMO_REQUESTS_PER_MINUTE=2):
        client = Client(REMOTE_ADDR="10.0.0.3")
        url = reverse("sandbox:landing")
        assert client.get(url).status_code == 200
        assert client.get(url).status_code == 200
        blocked = client.get(url)
        assert blocked.status_code == 429
        assert int(blocked["Retry-After"]) >= 1
        assert Client(REMOTE_ADDR="10.0.0.4").get(url).status_code == 200
        monkeypatch.setattr(time, "time", lambda: steady_clock + 61)
        assert client.get(url).status_code == 200


@pytest.mark.story("U347")
def test_per_sandbox_post_limit_and_counting(steady_clock):
    sandbox = _claimed()
    with override_settings(DEMO_POSTS_PER_MINUTE=2, DEMO_REQUESTS_PER_MINUTE=100):
        one = _logged_in(sandbox, "10.0.1.1")
        two = _logged_in(sandbox, "10.0.1.2")
        one.get(reverse("sandbox:landing"))
        sandbox.refresh_from_db()
        assert sandbox.write_count == 0
        one.post("/x/")
        two.post("/x/")
        blocked = one.post("/x/")
        assert blocked.status_code == 429
        assert int(blocked["Retry-After"]) >= 1
        sandbox.refresh_from_db()
        assert sandbox.write_count == 2


@pytest.mark.story("U347")
def test_write_budget():
    sandbox = _claimed(write_count=3)
    with override_settings(DEMO_WRITES_PER_SANDBOX=3):
        client = _logged_in(sandbox)
        response = client.post("/x/")
        assert response.status_code == 429
        assert "used all its 3 changes" in response.content.decode()
        assert int(response["Retry-After"]) >= 60
        sandbox.refresh_from_db()
        assert sandbox.write_count == 3
        assert client.get(reverse("sandbox:landing")).status_code == 200
        assert client.post(reverse("sandbox:end")).status_code != 429


@pytest.mark.story("U347")
def test_daily_bytes(monkeypatch, steady_clock):
    with override_settings(DEMO_DAILY_BYTES=100):
        client = Client(REMOTE_ADDR="10.0.0.5")
        url = reverse("sandbox:landing")
        assert client.get(url).status_code == 200
        response = client.get(url)
        assert response.status_code == 503
        assert "try again tomorrow" in response.content.decode().lower()
        assert int(response["Retry-After"]) >= 1
        monkeypatch.setattr(time, "time", lambda: steady_clock + 86400 + 60)
        assert client.get(url).status_code == 200


@pytest.mark.story("U347")
def test_disk_cap(monkeypatch):
    limit = 1024 * 1024
    spare = _claimed()
    spare.claimed_at = None
    spare.save()
    with override_settings(DEMO_MAX_DB_MB=1):
        client = Client(REMOTE_ADDR="10.0.0.6")
        monkeypatch.setattr(middleware_limits, "db_used_bytes", lambda: int(limit * 0.76))
        assert client.post(reverse("sandbox:start")).status_code == 503
        assert client.get(reverse("sandbox:landing")).status_code == 200
        spare.refresh_from_db()
        assert spare.claimed_at is None
        monkeypatch.setattr(middleware_limits, "db_used_bytes", lambda: int(limit * 0.74))
        assert client.post(reverse("sandbox:start")).status_code == 302


@pytest.mark.story("U347")
def test_db_used_bytes_positive():
    value = middleware_limits.db_used_bytes()
    assert isinstance(value, int)
    assert value > 0


@pytest.mark.story("U347")
def test_check_fixed_window():
    first = ratelimit.check_fixed_window("t", "a", 2, 60, now=120.0)
    assert first == (True, 1, 60)
    assert ratelimit.check_fixed_window("t", "a", 2, 60, now=130.0)[0] is True
    allowed, remaining, retry_after = ratelimit.check_fixed_window("t", "a", 2, 60, now=150.0)
    assert (allowed, remaining, retry_after) == (False, 0, 30)
    assert ratelimit.check_fixed_window("t", "a", 2, 60, now=180.0)[0] is True
