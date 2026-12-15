import importlib.util
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, User
from sandbox import conf
from sandbox.models import DemoSandbox

SETTINGS_PATH = Path(__file__).resolve().parents[2] / "config" / "settings.py"


def _load_settings(monkeypatch, **env):
    monkeypatch.setenv("DJANGO_DEMO_MODE", "1")
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    spec = importlib.util.spec_from_file_location("demo_settings_probe", SETTINGS_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sandbox(slot, **kwargs):
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    return DemoSandbox.objects.create(slot=slot, club=club, visitor=visitor, **kwargs)


@pytest.mark.story("U340")
def test_defaults(settings):
    assert settings.DEMO_MODE is False
    assert conf.demo_mode() is False
    assert conf.max_sandboxes() == 10
    assert conf.spare_sandboxes() == 2
    assert conf.idle_minutes() == 60
    assert conf.max_hours() == 24
    assert conf.claims_per_ip_per_day() == 3
    assert conf.requests_per_minute() == 60
    assert conf.posts_per_minute() == 15
    assert conf.writes_per_sandbox() == 300
    assert conf.max_body_bytes() == 32768
    assert conf.daily_bytes() == 1000000000
    assert conf.max_db_mb() == 200
    with override_settings(DEMO_MAX_SANDBOXES=50):
        assert conf.max_sandboxes() == 10


@pytest.mark.story("U340")
def test_live_site_unchanged(client, club, player, settings):
    assert client.get(reverse("home")).status_code == 302
    login = client.get(reverse("login"))
    assert login.status_code == 200
    assert login.context["DEMO_MODE"] is False
    assert login.context["demo_sandbox"] is None
    client.force_login(player)
    response = client.get(reverse("club_home", args=[club.slug]))
    assert response.status_code == 302
    assert response.url == f"/c/{club.slug}/accounts/dashboard/"
    assert "X-Robots-Tag" not in response.headers
    assert settings.SESSION_COOKIE_NAME == "sessionid"


@pytest.mark.story("U340")
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["landing", "start", "end"])
def test_stubs_404_when_off(client, name):
    url = reverse(f"sandbox:{name}")
    assert client.get(url).status_code == 404
    assert client.post(url).status_code == 404


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_stubs_when_on(client):
    with override_settings(DEMO_MODE=True):
        assert client.get(reverse("sandbox:landing")).status_code == 200
        assert client.get(reverse("sandbox:start")).status_code == 405
        assert client.post(reverse("sandbox:start")).status_code == 200
        assert client.get(reverse("sandbox:end")).status_code == 405
        assert client.post(reverse("sandbox:end")).status_code == 302


@pytest.mark.story("U341")
@pytest.mark.django_db
def test_slot_constraint():
    _sandbox(1)
    for slot in (11, 0, 1):
        with pytest.raises(IntegrityError), transaction.atomic():
            _sandbox(slot)


@pytest.mark.story("U342")
@pytest.mark.django_db
def test_expires_at():
    now = timezone.now()
    spare = _sandbox(1)
    assert spare.expires_at() is None
    assert spare.is_expired(now) is False

    claimed = now - timedelta(minutes=30)
    idle = _sandbox(2, claimed_at=claimed, last_seen_at=claimed + timedelta(minutes=10))
    assert idle.expires_at() == claimed + timedelta(minutes=70)
    assert idle.is_expired(claimed + timedelta(minutes=69)) is False
    assert idle.is_expired(claimed + timedelta(minutes=70)) is True

    old = now - timedelta(hours=23, minutes=30)
    aged = _sandbox(3, claimed_at=old, last_seen_at=now)
    assert aged.expires_at() == old + timedelta(hours=24)
    assert aged.is_expired(old + timedelta(hours=24, seconds=1)) is True


@pytest.mark.story("U340")
@pytest.mark.django_db
def test_for_user():
    from django.contrib.auth.models import AnonymousUser

    now = timezone.now()
    spare = _sandbox(1)
    live = _sandbox(2, claimed_at=now)
    ended = _sandbox(3, claimed_at=now, ended_at=now)
    assert DemoSandbox.objects.for_user(live.visitor) == live
    assert DemoSandbox.objects.for_user(spare.visitor) is None
    assert DemoSandbox.objects.for_user(ended.visitor) is None
    assert DemoSandbox.objects.for_user(AnonymousUser()) is None
    assert DemoSandbox.objects.for_user(None) is None


@pytest.mark.story("U345")
def test_demo_settings_overrides(monkeypatch):
    module = _load_settings(monkeypatch)
    assert module.MAILERS["default"]["BACKEND"] == "mail.backends.DisabledBackend"
    assert module.MAIL_ENABLED is False
    assert module.SESSION_COOKIE_NAME == "demo_sessionid"
    assert module.CSRF_COOKIE_NAME == "demo_csrftoken"
    assert module.SESSION_COOKIE_AGE == 86400
    assert module.DATA_UPLOAD_MAX_MEMORY_SIZE == 32768
    assert "max_page_count=51200" in module.DATABASES["default"]["OPTIONS"]["init_command"]


@pytest.mark.story("U340")
@pytest.mark.parametrize("name", ["DJANGO_SESSION_COOKIE_DOMAIN", "DJANGO_CSRF_COOKIE_DOMAIN"])
def test_demo_refuses_cookie_domain(monkeypatch, name):
    with pytest.raises(RuntimeError):
        _load_settings(monkeypatch, **{name: ".example.com"})
