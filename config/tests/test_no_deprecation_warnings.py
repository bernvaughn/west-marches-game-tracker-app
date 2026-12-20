"""Run Django start-up paths with deprecation warnings treated as errors."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parents[2]


@pytest.mark.story("U801")
@pytest.mark.parametrize(
    "args",
    [
        ["manage.py", "check"],
        ["manage.py", "makemigrations", "--check", "--dry-run"],
        ["-c", "import config.wsgi"],
    ],
    ids=["check", "makemigrations", "wsgi"],
)
def test_no_deprecation_warnings(args, tmp_path):
    env = os.environ.copy()
    env.update(
        DJANGO_DEBUG="1",
        DJANGO_SETTINGS_MODULE="config.settings",
        DATABASE_PATH=str(tmp_path / "db.sqlite3"),
    )
    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::DeprecationWarning",
            "-W",
            "error::PendingDeprecationWarning",
            *args,
        ],
        cwd=BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
