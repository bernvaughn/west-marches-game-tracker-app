"""Tests for scripts/screenshots.py server startup, env and timeout handling."""

import subprocess
import sys
import time

import pytest


@pytest.mark.story("U33")
def test_wait_for_raises_when_server_never_answers():
    """A server that never answers makes _wait_for raise within the timeout.

    Uses piped stdout/stderr like the real runserver child. Before the fix the
    timeout branch called communicate() on the live child and never returned.
    """
    from scripts.screenshots import _wait_for

    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(600)"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    start = time.time()
    try:
        with pytest.raises(RuntimeError, match="did not start"):
            _wait_for("http://127.0.0.1:1/", proc, timeout=2)
        assert time.time() - start < 10
        assert proc.poll() is not None
    finally:
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()


@pytest.mark.story("U33")
def test_wait_for_raises_when_server_exits_early(tmp_path):
    """A server that dies immediately makes _wait_for raise at once, with its log."""
    from scripts.screenshots import _wait_for

    log = tmp_path / "server.log"
    with log.open("wb") as log_file:
        proc = subprocess.Popen(
            [sys.executable, "-c", "print('boom'); raise SystemExit(3)"],
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    with pytest.raises(RuntimeError, match="exited early"):
        _wait_for("http://127.0.0.1:1/", proc, timeout=10, log=log)
    assert proc.returncode == 3
    assert "boom" in log.read_text()


@pytest.mark.story("U33")
def test_demo_env_disables_ssl_redirect(tmp_path):
    """The env given to the dev server answers http, not 301 to https."""
    from scripts.screenshots import _demo_env

    env = _demo_env(tmp_path / "db.sqlite3")
    assert env["DJANGO_SECURE_SSL_REDIRECT"] == "0"
    assert env["DJANGO_DEBUG"] == "1"
    assert env["DATABASE_PATH"] == str(tmp_path / "db.sqlite3")
