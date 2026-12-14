"""The screenshot script must time out instead of hanging on a dead server."""

import subprocess
import sys
import time

import pytest

from scripts.screenshots import _wait_for


@pytest.mark.story("U84")
def test_wait_for_raises_within_timeout_and_stops_server(tmp_path):
    log = tmp_path / "server.log"
    with open(log, "wb") as fh:
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(600)"],
            stdout=fh,
            stderr=subprocess.STDOUT,
        )
        try:
            start = time.time()
            with pytest.raises(RuntimeError):
                _wait_for("http://127.0.0.1:1/", proc, timeout=1, log=log)
            assert time.time() - start < 15
            assert proc.poll() is not None
        finally:
            if proc.poll() is None:
                proc.kill()
