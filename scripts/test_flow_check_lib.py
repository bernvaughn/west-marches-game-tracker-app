"""Browser-free tests for scripts/flow_check_lib.py.

These tests need no browser and run under the default pytest run.
"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from accounts.demo import DEMO_LOGINS  # noqa: E402
from scripts import flow_check_lib  # noqa: E402
from scripts.flow_check_lib import first_int, parse_coins, short_units, wait_until  # noqa: E402

REAL_DB = ROOT / "db.sqlite3"


def _real_db_mtime():
    try:
        return os.path.getmtime(REAL_DB)
    except FileNotFoundError:
        return None


class _FakeMessage:
    def __init__(self, type, text):
        self.type = type
        self.text = text


class _FakeResponse:
    def __init__(self, status, url):
        self.status = status
        self.url = url


class _FakePage:
    def __init__(self):
        self.handlers = {}

    def on(self, event, fn):
        self.handlers.setdefault(event, []).append(fn)


@pytest.mark.slow
def test_fresh_demo_db_creates_seeded_database(tmp_path):
    db_path = tmp_path / "demo.sqlite3"
    before = _real_db_mtime()
    env = flow_check_lib.fresh_demo_db(db_path)
    after = _real_db_mtime()

    # The real database is never touched.
    assert before == after
    # The returned env points at the temp file.
    assert env["DATABASE_PATH"] == str(db_path)
    assert env["DJANGO_SETTINGS_MODULE"] == "config.settings"
    assert env["DJANGO_DEBUG"] == "1"
    assert db_path.exists()

    con = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert "django_migrations" in tables  # migrate ran
        assert "accounts_user" in tables
        assert "accounts_club" in tables
        assert con.execute("SELECT 1 FROM accounts_user WHERE email='alice@example.com'").fetchone()
        assert con.execute("SELECT 1 FROM accounts_club WHERE slug='demo'").fetchone()
    finally:
        con.close()


def test_fresh_demo_db_refuses_non_empty_file(tmp_path):
    db_path = tmp_path / "demo.sqlite3"
    db_path.write_bytes(b"not empty")
    with pytest.raises(FileExistsError):
        flow_check_lib.fresh_demo_db(db_path)


def test_role_emails_match_demo_logins():
    demo_emails = {email for email, _label in DEMO_LOGINS}
    assert set(flow_check_lib.ROLE_EMAILS.values()) <= demo_emails


def test_recorder_collects_problems():
    page = _FakePage()
    rec = flow_check_lib.Recorder()
    rec.attach(page)

    console_handler = page.handlers["console"][0]
    pageerror_handler = page.handlers["pageerror"][0]
    response_handler = page.handlers["response"][0]

    # Console error is collected.
    console_handler(_FakeMessage("error", "oops"))
    assert rec.console_errors == ["oops"]
    # Console warning is ignored.
    console_handler(_FakeMessage("warning", "noise"))
    assert rec.console_errors == ["oops"]
    # CSP message goes to both console errors and CSP violations.
    console_handler(_FakeMessage("error", "Content Security Policy: violated"))
    assert rec.console_errors == ["oops", "Content Security Policy: violated"]
    assert rec.csp_violations == ["Content Security Policy: violated"]
    # Page error is collected.
    pageerror_handler(RuntimeError("boom"))
    assert rec.page_errors == ["boom"]
    # 200 is ignored; 4xx/5xx are collected.
    response_handler(_FakeResponse(200, "http://x/ok"))
    response_handler(_FakeResponse(404, "http://x/missing"))
    response_handler(_FakeResponse(500, "http://x/broke"))
    assert rec.http_errors == ["404 http://x/missing", "500 http://x/broke"]
    # rec is not clean because it collected a console error above.

    # A fresh recorder starts clean; check() logs controls and flips clean.
    clean_rec = flow_check_lib.Recorder()
    clean_rec.check("f", "/u", "c1", "expected1")
    clean_rec.check("f", "/u", "c2", "expected2")
    clean_rec.check("f", "/u", "c3", "expected3")
    assert clean_rec.controls_tried == 3
    assert clean_rec.clean

    clean_rec.check("f", "/u", "bad", "x", ok=False)
    assert not clean_rec.clean
    problems = clean_rec.problems()
    assert any("bad" in p for p in problems)

    mark = clean_rec.mark()
    clean_rec.check("f", "/u", "c4", "x", ok=False)
    since = clean_rec.since(mark)
    assert len(since) == 1
    assert clean_rec.summary()["controls_tried"] == 5


def test_recorder_known_bug_is_reported_but_not_a_problem():
    """A check that fails on a known, filed bug stays out of the problems list."""
    rec = flow_check_lib.Recorder()
    rec.check(
        "f",
        "/u",
        "legend overflow",
        "scrollWidth <= innerWidth",
        ok=False,
        known_bug="cancelled bug 01a22af1-329f-7258-8070-d868fb8805bc",
    )
    assert rec.clean
    assert rec.problems() == []
    assert rec.known_issues == [
        "known bug cancelled bug 01a22af1-329f-7258-8070-d868fb8805bc: "
        "check failed [f] legend overflow: expected 'scrollWidth <= innerWidth', got None"
    ]

    # A plain failure is still a problem.
    rec.check("f", "/u", "real failure", "x", ok=False)
    assert not rec.clean
    assert len(rec.problems()) == 1


def test_server_env_defaults_and_resend_key():
    base = {
        "DATABASE_PATH": "/tmp/x.sqlite3",
        "DJANGO_SETTINGS_MODULE": "config.settings",
    }
    env = flow_check_lib._server_env(base)
    assert env["DJANGO_SECURE_SSL_REDIRECT"] == "0"
    assert env["RATELIMIT_LOGIN_ATTEMPTS"] == "100000"
    assert env["RATELIMIT_MCP_ATTEMPTS"] == "100000"
    assert "RESEND_API_KEY" not in env
    # Caller key is kept.
    base_with_key = dict(base)
    base_with_key["RESEND_API_KEY"] = "dummy"
    env_with_key = flow_check_lib._server_env(base_with_key)
    assert env_with_key["RESEND_API_KEY"] == "dummy"
    # Explicit caller values are not overridden by setdefault.
    base_debug = dict(base)
    base_debug["DJANGO_DEBUG"] = "0"
    assert flow_check_lib._server_env(base_debug)["DJANGO_DEBUG"] == "0"


def test_fresh_demo_db_env_drops_inherited_resend_key(tmp_path, monkeypatch):
    """The real path: process env -> fresh_demo_db -> run_server env."""
    monkeypatch.setenv("RESEND_API_KEY", "inherited")
    monkeypatch.setattr(flow_check_lib.subprocess, "run", lambda *a, **k: None)
    env = flow_check_lib.fresh_demo_db(tmp_path / "demo.sqlite3")
    assert "RESEND_API_KEY" not in env
    assert "RESEND_API_KEY" not in flow_check_lib._server_env(env)
    # A key the caller adds afterwards survives.
    env["RESEND_API_KEY"] = "caller"
    assert flow_check_lib._server_env(env)["RESEND_API_KEY"] == "caller"


def test_recorder_counts_non_error_csp_message_as_problem():
    page = _FakePage()
    rec = flow_check_lib.Recorder(page)
    page.handlers["console"][0](_FakeMessage("warning", "Content Security Policy: blocked"))
    assert rec.csp_violations == ["Content Security Policy: blocked"]
    assert not rec.clean


def test_source_guard_no_wait_for_function_or_pkill():
    source = Path(flow_check_lib.__file__).read_text()
    assert "wait_for_function" not in source
    assert "pkill" not in source


def test_parse_coins_sums_units_to_copper():
    assert parse_coins(["60 gp"]) == 6000
    assert parse_coins(["1 pp", "2 gp", "5 sp", "3 cp"]) == 1000 + 200 + 50 + 3
    assert parse_coins(["1,250 gp"]) == 125000


def test_parse_coins_rejects_unreadable_text():
    assert parse_coins([]) is None
    assert parse_coins(["lots"]) is None


def test_first_int_reads_quantity_not_substrings():
    assert first_int("× 3") == 3
    assert first_int("25 sheet") == 25
    assert first_int("× 10") == 10
    assert first_int(None) is None
    assert first_int("none") is None


def test_wait_until_returns_value_or_none():
    assert wait_until(lambda: "ok", timeout=1) == "ok"
    assert wait_until(lambda: False, timeout=0.2, interval=0.05) is None


def test_wait_until_swallows_errors_while_polling():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("not yet")
        return True

    assert wait_until(flaky, timeout=2, interval=0.01) is True


@pytest.mark.story("U986")
def test_coin_reader_ignores_full_unit_name():
    for text in ("60 gpgold pieces", "60 gp\ngold pieces", "60 gp"):
        assert parse_coins([text]) == 6000
    assert short_units("2000 cpcopper pieces") == "2000 cp"
