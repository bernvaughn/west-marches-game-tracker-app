import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest
from django.core.cache.backends.filebased import FileBasedCache
from django.http import HttpResponse
from django.test import override_settings
from django.urls import reverse

from accounts import ratelimit
from accounts.ratelimit import check_rate_limit, login_account_key
from accounts.signals import SOURCES, password_set
from mail.tokens import issue

REPO_ROOT = Path(__file__).resolve().parents[2]
STRONG = "Tr0ub4dor&3-horse-staple"
FILE_BACKEND = "django.core.cache.backends.filebased.FileBasedCache"


@pytest.fixture
def file_cache(tmp_path):
    caches = {"default": {"BACKEND": FILE_BACKEND, "LOCATION": str(tmp_path)}}
    with override_settings(CACHES=caches):
        from django.core.cache import cache

        cache.clear()
        yield tmp_path


@pytest.mark.story("U399")
def test_two_workers_share_a_count(tmp_path):
    worker_a = FileBasedCache(str(tmp_path), {})
    worker_b = FileBasedCache(str(tmp_path), {})
    key = "ratelimit:t:x:60"
    with mock.patch.object(ratelimit, "cache", worker_a):
        assert [check_rate_limit(key, 3, 60)[0] for _ in range(2)] == [True, True]
    with mock.patch.object(ratelimit, "cache", worker_b):
        assert check_rate_limit(key, 3, 60)[0] is True
        assert check_rate_limit(key, 3, 60)[0] is False
    assert worker_a.get(key)[1] == 3


@pytest.mark.story("U399")
def test_long_window_holds_past_300_seconds(tmp_path):
    cache = FileBasedCache(str(tmp_path), {})
    key = "ratelimit:t:long:3600"
    with mock.patch.object(ratelimit, "cache", cache):
        with mock.patch("time.time", return_value=1_000_000.0):
            assert check_rate_limit(key, 2, 3600)[0]
            assert check_rate_limit(key, 2, 3600)[0]
        with mock.patch("time.time", return_value=1_000_301.0):
            allowed, _, retry_after = check_rate_limit(key, 2, 3600)
    assert allowed is False
    assert retry_after == 3299


@pytest.mark.story("U399")
@pytest.mark.django_db
def test_login_account_counter_holds_past_300_seconds(file_cache, player, client):
    url = reverse("login")
    with mock.patch("time.time", return_value=1_000_000.0):
        for i in range(10):
            client.post(
                url, {"username": player.email, "password": "bad"}, REMOTE_ADDR=f"9.9.9.{i}"
            )
    with mock.patch("time.time", return_value=1_000_301.0):
        resp = client.post(url, {"username": player.email, "password": "pw"}, REMOTE_ADDR="8.8.8.8")
    assert resp.status_code == 429


@pytest.mark.story("U407")
@pytest.mark.django_db
def test_completed_reset_clears_failed_sign_in_counter(
    file_cache, player, client, django_capture_on_commit_callbacks
):
    from django.core.cache import cache

    url = reverse("login")
    for i in range(10):
        client.post(url, {"username": player.email, "password": "bad"}, REMOTE_ADDR=f"9.9.9.{i}")
    assert cache.get(login_account_key(player.email)) is not None
    token = issue("password_reset", player)
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(f"/mail/reset/{token}/", {"password": STRONG, "confirm": STRONG})
    assert resp.status_code == 302
    assert cache.get(login_account_key(player.email)) is None
    resp = client.post(url, {"username": player.email, "password": STRONG}, REMOTE_ADDR="7.7.7.7")
    assert resp.status_code == 302


@pytest.mark.story("U407")
@pytest.mark.django_db
@pytest.mark.parametrize("source", SOURCES)
def test_every_source_clears_counter(file_cache, player, source):
    from django.core.cache import cache

    cache.set(login_account_key(player.email), (1.0, 9), 100)
    password_set.send(sender=type(player), user=player, source=source, revoke_agents=False)
    assert cache.get(login_account_key(player.email)) is None


def _settings_cache(alias="default", **extra):
    env = {
        "PATH": "/usr/bin:/bin",
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_SECRET_KEY": "k-" + os.urandom(24).hex(),
        "DJANGO_ALLOWED_HOSTS": "app.downtimemarket.com",
        "DATABASE_PATH": "/tmp/unused.db",
        **extra,
    }
    code = f"from django.conf import settings; print(settings.CACHES[{alias!r}])"
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr
    return out.stdout


@pytest.mark.story("U399")
def test_production_default_is_file_cache():
    out = _settings_cache()
    assert FILE_BACKEND in out
    assert "/var/lib/downtime/cache" in out


@pytest.mark.story("U399")
def test_cache_backend_variable_wins():
    out = _settings_cache(DJANGO_CACHE_BACKEND="django.core.cache.backends.locmem.LocMemCache")
    assert "LocMemCache" in out


@pytest.mark.story("U399")
def test_no_redis_text_remains():
    for name in ("config/settings.py", "deploy/downtime.env.example", "docs/DEPLOY.md"):
        assert "redis" not in (REPO_ROOT / name).read_text().lower()


@pytest.mark.story("U1020")
def test_production_lockouts_cache_is_a_separate_file_cache():
    out = _settings_cache("lockouts")
    assert FILE_BACKEND in out
    assert "/var/lib/downtime/lockouts" in out
    assert "'MAX_ENTRIES': 100000" in out


@pytest.mark.story("U1020")
def test_lockout_location_variable_wins():
    out = _settings_cache("lockouts", DJANGO_LOCKOUT_CACHE_LOCATION="/srv/x/lock")
    assert "/srv/x/lock" in out


@pytest.fixture
def two_caches(tmp_path):
    caches = {
        "default": {
            "BACKEND": FILE_BACKEND,
            "LOCATION": str(tmp_path / "default"),
            "OPTIONS": {"MAX_ENTRIES": 5, "CULL_FREQUENCY": 0},
        },
        "lockouts": {"BACKEND": FILE_BACKEND, "LOCATION": str(tmp_path / "lockouts")},
    }
    with override_settings(CACHES=caches):
        from django.core.cache import caches as handler

        handler["default"].clear()
        handler["lockouts"].clear()
        yield handler


@pytest.mark.story("U1020")
@pytest.mark.django_db
def test_account_lockout_survives_a_full_default_cache(two_caches, player, client):
    url = reverse("login")
    with mock.patch("time.time", return_value=1_000_000.0):
        for i in range(10):
            client.post(
                url, {"username": player.email, "password": "bad"}, REMOTE_ADDR=f"9.9.9.{i}"
            )
        assert two_caches["lockouts"].get(login_account_key(player.email)) is not None
        assert two_caches["default"].get(login_account_key(player.email)) is None
        for n in range(50):
            two_caches["default"].set(f"ratelimit:healthz:{n}:60", (1.0, 1), 60)
        resp = client.post(url, {"username": player.email, "password": "pw"}, REMOTE_ADDR="8.8.8.8")
    assert resp.status_code == 429


@pytest.mark.story("U1020")
@pytest.mark.django_db
def test_good_sign_in_and_new_password_clear_the_lockout_counter(two_caches, player, client):
    url = reverse("login")
    key = login_account_key(player.email)
    for i in range(3):
        client.post(url, {"username": player.email, "password": "bad"}, REMOTE_ADDR=f"9.9.9.{i}")
    assert two_caches["lockouts"].get(key) is not None
    from accounts.ratelimit import clear_login_failures

    clear_login_failures(None, player)
    assert two_caches["lockouts"].get(key) is None
    client.post(url, {"username": player.email, "password": "bad"}, REMOTE_ADDR="9.9.9.9")
    assert two_caches["lockouts"].get(key) is not None
    player.set_password(STRONG)
    player.save()
    resp = client.post(url, {"username": player.email, "password": STRONG}, REMOTE_ADDR="7.7.7.7")
    assert resp.status_code == 302
    assert two_caches["lockouts"].get(key) is None


@pytest.mark.story("U1020")
def test_lockout_decorator_uses_the_lockout_cache(two_caches, rf):
    view = ratelimit.rate_limit("t", 1, 60, key_func=lambda r: "u", lockout=True)(
        lambda r: HttpResponse("ok")
    )
    assert view(rf.get("/")).status_code == 200
    assert view(rf.get("/")).status_code == 429
    assert two_caches["lockouts"].get(ratelimit.get_rate_limit_key("t", "u", 60)) is not None
    assert two_caches["default"].get(ratelimit.get_rate_limit_key("t", "u", 60)) is None
