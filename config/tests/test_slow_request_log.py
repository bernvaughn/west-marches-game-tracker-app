import logging

import pytest
from django.conf import settings
from django.test import override_settings

from config import middleware

pytestmark = [pytest.mark.story("U985"), pytest.mark.django_db]


def _clock(step):
    state = {"t": 0.0}

    def tick():
        state["t"] += step
        return state["t"]

    return tick


def _lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "wm.slow_request"]


def test_slow_request_logs_one_line(client, monkeypatch, caplog):
    monkeypatch.setattr(middleware, "_clock", _clock(2.0))
    with caplog.at_level(logging.WARNING, logger="wm.slow_request"):
        response = client.get("/healthz")
    lines = _lines(caplog)
    assert len(lines) == 1
    assert lines[0].startswith("slow_request method=GET route=healthz")
    assert f"status={response.status_code}" in lines[0]
    assert "ms=2000" in lines[0]
    assert "queries=" in lines[0]


def test_fast_request_logs_nothing(client, monkeypatch, caplog):
    monkeypatch.setattr(middleware, "_clock", _clock(0.1))
    with caplog.at_level(logging.WARNING, logger="wm.slow_request"):
        client.get("/healthz")
    assert _lines(caplog) == []


def test_limit_is_read_from_settings(client, monkeypatch, caplog):
    monkeypatch.setattr(middleware, "_clock", _clock(5.0))
    with caplog.at_level(logging.WARNING, logger="wm.slow_request"):
        with override_settings(SLOW_REQUEST_MS=0):
            client.get("/healthz")
        assert _lines(caplog) == []
        monkeypatch.setattr(middleware, "_clock", _clock(0.1))
        with override_settings(SLOW_REQUEST_MS=50):
            client.get("/healthz")
    assert len(_lines(caplog)) == 1


def test_token_url_logs_pattern_only(client, django_user_model, monkeypatch, caplog):
    user = django_user_model.objects.create_user(email="x@example.com", password="pw-12345-abc")
    client.force_login(user)
    monkeypatch.setattr(middleware, "_clock", _clock(2.0))
    with caplog.at_level(logging.WARNING, logger="wm.slow_request"):
        client.get("/join/SECRETTOKEN123/?email=x@example.com&next=/secret")
    lines = _lines(caplog)
    assert len(lines) == 1
    line = lines[0]
    assert "route=join/<str:token>/" in line
    for forbidden in ("SECRETTOKEN123", "?", "x@example.com", "/secret", "SELECT"):
        assert forbidden not in line
    assert f"user={user.pk}" not in line


def test_unknown_path_is_unresolved(client, monkeypatch, caplog):
    monkeypatch.setattr(middleware, "_clock", _clock(2.0))
    with caplog.at_level(logging.WARNING, logger="wm.slow_request"):
        client.get("/no-such-page-xyz/")
    lines = _lines(caplog)
    assert len(lines) == 1
    assert "route=unresolved" in lines[0]
    assert "status=404" in lines[0]


def test_middleware_is_first():
    assert settings.MIDDLEWARE[0] == "config.middleware.SlowRequestLogMiddleware"
