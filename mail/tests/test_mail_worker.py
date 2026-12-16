"""Tests for the long-running mail worker and the shared mail cycle."""

import logging
import os
import signal
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command

from mail import jobs
from mail.management.commands import mail_worker
from mail.management.commands.mail_worker import seconds_to_next_minute
from mail.models import JobRun
from mail.runner import run_mail_cycle

MOD = "mail.management.commands.mail_worker"


@pytest.fixture
def worker_patches():
    with (
        patch(f"{MOD}.run_mail_cycle") as cycle,
        patch(f"{MOD}.close_old_connections") as close,
        patch(f"{MOD}.time") as fake_time,
    ):
        clock = {"t": 1000.0}
        fake_time.time.side_effect = lambda: clock["t"]

        def sleep(seconds):
            clock["t"] += seconds

        fake_time.sleep.side_effect = sleep
        yield cycle, close, fake_time


@pytest.mark.story("U447")
def test_max_cycles_runs_cycles_and_sleeps_between(worker_patches):
    cycle, close, fake_time = worker_patches
    call_command("mail_worker", "--max-cycles", "2")
    assert cycle.call_count == 2
    assert close.call_count == 2
    slept = sum(c.args[0] for c in fake_time.sleep.call_args_list)
    assert slept == pytest.approx(seconds_to_next_minute(1000.0))


@pytest.mark.story("U447")
def test_failed_cycle_is_logged_and_loop_goes_on(worker_patches, caplog):
    cycle, _close, _time = worker_patches
    cycle.side_effect = [RuntimeError("boom"), None]
    with caplog.at_level(logging.ERROR):
        call_command("mail_worker", "--max-cycles", "2")
    assert cycle.call_count == 2
    assert "Mail cycle failed" in caplog.text


@pytest.mark.story("U447")
def test_sigterm_ends_loop_after_cycle_without_sleep(worker_patches):
    cycle, _close, fake_time = worker_patches
    cycle.side_effect = lambda: os.kill(os.getpid(), signal.SIGTERM)
    old = signal.getsignal(signal.SIGTERM)
    call_command("mail_worker")
    assert cycle.call_count == 1
    fake_time.sleep.assert_not_called()
    assert signal.getsignal(signal.SIGTERM) == old


@pytest.mark.story("U447")
def test_seconds_to_next_minute():
    assert seconds_to_next_minute(0) == 60
    assert seconds_to_next_minute(59.5) == pytest.approx(0.5)
    assert seconds_to_next_minute(120.25) == pytest.approx(59.75)
    assert mail_worker.seconds_to_next_minute is seconds_to_next_minute


@pytest.fixture
def clean_jobs():
    saved = dict(jobs._jobs)
    yield
    jobs._jobs.clear()
    jobs._jobs.update(saved)


@pytest.mark.django_db
@pytest.mark.story("U447")
def test_run_mail_cycle_records_job_runs(clean_jobs, caplog):
    ok_fn = MagicMock()

    def bad():
        raise ValueError("nope")

    jobs.register_job("worker_ok", ok_fn)
    jobs.register_job("worker_bad", bad)
    with caplog.at_level(logging.ERROR):
        run_mail_cycle()
    ok_fn.assert_called_once()
    assert JobRun.objects.get(name="worker_ok").ok is True
    bad_run = JobRun.objects.get(name="worker_bad")
    assert bad_run.ok is False
    assert "ValueError: nope" in bad_run.note
    assert "Job worker_bad failed" in caplog.text
