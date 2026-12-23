"""A device that signed in before can still sign in while its email is blocked."""

import itertools
import re
import time

import pytest
from django.core import signing
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse

from accounts.models import Membership, User
from accounts.ratelimit import login_account_key
from accounts.views.core import KNOWN_DEVICE_COOKIE, KNOWN_DEVICE_SALT

NOW = 1_000_000.0
FILE_BACKEND = "django.core.cache.backends.filebased.FileBasedCache"
_ips = itertools.count(1)


@pytest.fixture(autouse=True)
def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "time", lambda: NOW)
    caches = {"default": {"BACKEND": FILE_BACKEND, "LOCATION": str(tmp_path)}}
    with override_settings(CACHES=caches):
        cache.clear()
        yield


def _post(client, email, password):
    ip = f"10.1.{next(_ips) // 250}.{next(_ips) % 250 + 1}"
    return client.post(reverse("login"), {"username": email, "password": password}, REMOTE_ADDR=ip)


def _block(email):
    fresh = Client()
    for _ in range(10):
        assert _post(fresh, email, "wrong").status_code == 200


def _known_client(email):
    client = Client()
    assert _post(client, email, "pw").status_code == 302
    return client


def _cookie_pairs(client):
    return signing.loads(client.cookies[KNOWN_DEVICE_COOKIE].value, salt=KNOWN_DEVICE_SALT)


def _plain(response):
    body = response.content.decode()
    return re.sub(r"[A-Za-z0-9]{64}", "TOKEN", body)


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_blocked_email_without_mark_gets_429(player):
    _block(player.email)
    assert _post(Client(), player.email, "pw").status_code == 429


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_sign_in_sets_the_cookie(player):
    with override_settings(SESSION_COOKIE_SECURE=True):
        client = Client()
        _post(client, player.email, "pw")
    morsel = client.cookies[KNOWN_DEVICE_COOKIE]
    assert morsel["httponly"]
    assert morsel["samesite"] == "Lax"
    assert morsel["max-age"] == 15552000
    assert morsel["path"] == reverse("login")
    assert morsel["secure"]


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_known_device_signs_in_after_sign_out(player):
    client = _known_client(player.email)
    client.post(reverse("logout"))
    _block(player.email)
    assert _post(client, player.email, "pw").status_code == 302


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_known_device_has_its_own_limit(player, monkeypatch):
    client = _known_client(player.email)
    client.post(reverse("logout"))
    _block(player.email)
    for _ in range(5):
        assert _post(client, player.email, "wrong").status_code == 200
    assert _post(client, player.email, "pw").status_code == 429
    monkeypatch.setattr(time, "time", lambda: NOW + 901)
    assert _post(client, player.email, "pw").status_code == 302


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_password_change_ends_the_mark(player):
    client = _known_client(player.email)
    client.post(reverse("logout"))
    player.set_password("new-pw-123456")
    player.save()
    cache.set(login_account_key(player.email), (NOW, 10), 900)
    assert _post(client, player.email, "new-pw-123456").status_code == 429


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_blocked_answer_is_the_same_for_any_email(player, other_player):
    ghost = "nobody@example.com"
    _block(player.email)
    _block(ghost)
    marked = _known_client(other_player.email)
    marked.post(reverse("logout"))
    for client in (Client(), marked):
        a = _post(client, player.email, "pw")
        b = _post(client, ghost, "pw")
        assert a.status_code == b.status_code == 429
        assert a.get("Retry-After") == b.get("Retry-After")
        for header in a.headers:
            if header.lower().startswith("x-ratelimit"):
                assert a[header] == b[header]
        assert _plain(a) == _plain(b)
        assert KNOWN_DEVICE_COOKIE not in a.cookies
        assert KNOWN_DEVICE_COOKIE not in b.cookies


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_forged_or_foreign_cookie_gets_429(player, other_player):
    _block(player.email)
    forged = Client()
    forged.cookies[KNOWN_DEVICE_COOKIE] = "garbage:value:here"
    assert _post(forged, player.email, "pw").status_code == 429
    foreign = _known_client(other_player.email)
    foreign.post(reverse("logout"))
    assert _post(foreign, player.email, "pw").status_code == 429


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_cookie_keeps_five_accounts_newest_first(club):
    users = []
    for i in range(6):
        user = User.objects.create_user(f"u{i}@example.com", password="pw", display_name=f"U{i}")
        Membership.objects.create(user=user, club=club)
        users.append(user)
    client = Client()
    for user in users:
        assert _post(client, user.email, "pw").status_code == 302
        client.post(reverse("logout"))
    ids = [pair[0] for pair in _cookie_pairs(client)]
    assert ids == [u.pk for u in reversed(users[1:])]


@pytest.mark.story("U960")
@pytest.mark.django_db
def test_wrong_password_from_known_device_counts_for_the_email(player):
    client = _known_client(player.email)
    client.post(reverse("logout"))
    cache.set(login_account_key(player.email), (NOW, 9), 900)
    assert _post(client, player.email, "wrong").status_code == 200
    assert cache.get(login_account_key(player.email))[1] == 10
    assert _post(Client(), player.email, "pw").status_code == 429
