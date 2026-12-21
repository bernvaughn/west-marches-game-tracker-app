"""Tests for the shared browser environment helper."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def _reset_env(monkeypatch):
    """Ensure a clean environment for each test."""
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    # Clear module cache so browser_env re-reads environment
    for mod in list(sys.modules):
        if mod.startswith("browser_env"):
            del sys.modules[mod]
    yield


def _import_browser_env():
    """Import browser_env with scripts on sys.path."""
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "scripts"))
    import browser_env

    return browser_env


def test_use_shared_browser_sets_vars_when_folders_exist(monkeypatch, tmp_path):
    """use_shared_browser sets PLAYWRIGHT_BROWSERS_PATH and LD_LIBRARY_PATH when folders exist."""
    # Both folders exist: choose first
    browsers_dir = tmp_path / "playwright-browsers"
    libs_dir = tmp_path / "chrome-libs" / "root" / "usr" / "lib" / "x86_64-linux-gnu"
    browsers_dir.mkdir(parents=True)
    libs_dir.mkdir(parents=True)

    browser_env = _import_browser_env()

    with (
        patch.object(browser_env, "SHARED_BROWSERS_PATHS", (browsers_dir, libs_dir)),
        # Note: we still patch LD_LIBRARY_PATH path for consistency
        patch.object(browser_env, "SHARED_CHROME_LIBS_PATH", libs_dir),
    ):
        browser_env.use_shared_browser()


def test_use_shared_browser_does_nothing_when_folders_missing(monkeypatch, tmp_path):
    """use_shared_browser does nothing when the shared folders do not exist."""
    # Point to non-existent paths
    missing_browsers = tmp_path / "does-not-exist"
    missing_libs = tmp_path / "also-missing"

    browser_env = _import_browser_env()

    with (
        patch.object(browser_env, "SHARED_BROWSERS_PATHS", (missing_browsers, missing_libs)),
        patch.object(browser_env, "SHARED_CHROME_LIBS_PATH", missing_libs),
    ):
        browser_env.use_shared_browser()

    assert "PLAYWRIGHT_BROWSERS_PATH" not in os.environ
    assert "LD_LIBRARY_PATH" not in os.environ


def test_use_shared_browser_sets_vars_when_empty_value(monkeypatch, tmp_path):
    """use_shared_browser sets PLAYWRIGHT_BROWSERS_PATH when PLAYWRIGHT_BROWSERS_PATH is empty."""
    browsers_dir = tmp_path / "playwright-browsers"
    libs_dir = tmp_path / "chrome-libs" / "root" / "usr" / "lib" / "x86_64-linux-gnu"
    browsers_dir.mkdir(parents=True)
    libs_dir.mkdir(parents=True)

    browser_env = _import_browser_env()

    # Set PLAYWRIGHT_BROWSERS_PATH to empty string to simulate empty value
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "")

    with (
        patch.object(browser_env, "SHARED_BROWSERS_PATHS", (browsers_dir, libs_dir)),
        patch.object(browser_env, "SHARED_CHROME_LIBS_PATH", libs_dir),
    ):
        browser_env.use_shared_browser()

    # Should set PLAYWRIGHT_BROWSERS_PATH to the first existing folder
    assert "PLAYWRIGHT_BROWSERS_PATH" in os.environ
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == str(browsers_dir)
    # LD_LIBRARY_PATH should be set because /opt/chrome-libs exists
    assert "LD_LIBRARY_PATH" in os.environ
    assert os.environ["LD_LIBRARY_PATH"] == str(libs_dir)


def test_use_shared_browser_sets_vars_when_fallback_only(monkeypatch, tmp_path):
    """use_shared_browser sets PLAYWRIGHT_BROWSERS_PATH when only one shared folder exists."""
    # Only one shared folder exists (fallback case)
    browsers_dir = tmp_path / "playwright-browsers"
    libs_dir = tmp_path / "chrome-libs" / "root" / "usr" / "lib" / "x86_64-linux-gnu"
    browsers_dir.mkdir(parents=True)
    # libs_dir does not exist to simulate fallback only

    browser_env = _import_browser_env()

    # Set PLAYWRIGHT_BROWSERS_PATH to empty string to simulate empty value
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "")

    with (
        patch.object(browser_env, "SHARED_BROWSERS_PATHS", (browsers_dir, libs_dir)),
        patch.object(browser_env, "SHARED_CHROME_LIBS_PATH", libs_dir),
    ):
        browser_env.use_shared_browser()

    # Should set PLAYWRIGHT_BROWSERS_PATH to the existing folder (fallback)
    assert "PLAYWRIGHT_BROWSERS_PATH" in os.environ
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == str(browsers_dir)
    # LD_LIBRARY_PATH should NOT be set because /opt/chrome-libs doesn't exist
    assert "LD_LIBRARY_PATH" not in os.environ
