"""Tests for the optional mail heartbeat."""

import logging
from unittest.mock import MagicMock, patch

import httpx
import pytest

from mail import hooks_heartbeat, jobs
from mail.models import JobRun
from mail.runner import run_mail_cycle

URL = "https://hc-ping.com/secret-uuid-1234"


@pytest.fixture
def clean_jobs():
    saved = dict(jobs._jobs)
    yield
    jobs._jobs.clear()
    jobs._jobs.update(saved)


@pytest.mark.story("U446")
def test_unset_url_makes_no_request(settings):
    settings.MAIL_HEARTBEAT_URL = ""
    with patch("mail.hooks_heartbeat.httpx.get") as get:
        hooks_heartbeat.ping_heartbeat()
    get.assert_not_called()


@pytest.mark.story("U446")
def test_set_url_sends_one_plain_get(settings):
    settings.MAIL_HEARTBEAT_URL = URL
    with patch("mail.hooks_heartbeat.httpx.get") as get:
        hooks_heartbeat.ping_heartbeat()
    get.assert_called_once_with(URL, timeout=5.0)


@pytest.mark.story("U446")
@pytest.mark.parametrize(
    "effect",
    [
        httpx.ReadTimeout("slow"),
        httpx.ConnectError("down"),
        "http500",
    ],
)
def test_failed_ping_warns_and_never_raises(settings, caplog, effect):
    settings.MAIL_HEARTBEAT_URL = URL
    if effect == "http500":
        request = httpx.Request("GET", URL)
        response = httpx.Response(500, request=request)
        patcher = patch("mail.hooks_heartbeat.httpx.get", return_value=response)
    else:
        patcher = patch("mail.hooks_heartbeat.httpx.get", side_effect=effect)
    with patcher, caplog.at_level(logging.WARNING):
        hooks_heartbeat.ping_heartbeat()
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "hc-ping.com" in caplog.text
    assert "secret-uuid-1234" not in caplog.text


@pytest.mark.story("U446")
def test_register_adds_job(clean_jobs):
    hooks_heartbeat.register()
    assert "mail_heartbeat" in dict(jobs.registered_jobs())


@pytest.mark.django_db
@pytest.mark.story("U446")
def test_cycle_survives_failing_ping(clean_jobs, settings):
    settings.MAIL_HEARTBEAT_URL = URL
    jobs._jobs.clear()
    hooks_heartbeat.register()
    with (
        patch("mail.runner.call_command", MagicMock()),
        patch("mail.hooks_heartbeat.httpx.get", side_effect=httpx.ConnectError("down")),
    ):
        run_mail_cycle()
    assert JobRun.objects.get(name="mail_heartbeat").ok is True
