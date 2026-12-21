"""Shared browser environment setup for Playwright.

On the CodeHerder agent machine, Playwright's Chromium and its required libraries
are installed in shared, readable folders:
- /opt/pw (contains chromium-1259 and chromium_headless_shell-1259)
- /opt/playwright-browsers (older fallback, used only when /opt/pw is absent)
- /opt/chrome-libs/root/usr/lib/x86_64-linux-gnu (extra shared libraries)

This module configures the environment to use those folders automatically when
they exist, without overriding values the user has already set.
"""

from __future__ import annotations

import os
from pathlib import Path

SHARED_BROWSERS_PATHS = (Path("/opt/pw"), Path("/opt/playwright-browsers"))
SHARED_CHROME_LIBS_PATH = Path("/opt/chrome-libs/root/usr/lib/x86_64-linux-gnu")


def use_shared_browser() -> None:
    """Configure Playwright to use the shared browser installation if available.

    - Tries the shared browser folders in order (/opt/pw first) and sets
      PLAYWRIGHT_BROWSERS_PATH to the first one that exists, but only when the
      variable is unset or empty.
    - If /opt/chrome-libs/root/usr/lib/x86_64-linux-gnu exists and LD_LIBRARY_PATH
      is not already set, set it to that path.
    - Does nothing when the folders do not exist (so laptops and CI are unaffected).
    - Never overrides a value the person already set.
    """
    if not os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        for path in SHARED_BROWSERS_PATHS:
            if path.exists():
                os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(path)
                break

    # Set LD_LIBRARY_PATH if not already set and shared folder exists
    if "LD_LIBRARY_PATH" not in os.environ:
        if SHARED_CHROME_LIBS_PATH.exists():
            os.environ["LD_LIBRARY_PATH"] = str(SHARED_CHROME_LIBS_PATH)


def check_browser(pw) -> None:
    """Verify that Playwright can launch Chromium.

    If the browser cannot be found, prints a clear one-line message with
    instructions and re-raises the original exception.

    Args:
        pw: A Playwright instance from `sync_playwright()`.

    Raises:
        The original exception from `pw.chromium.launch()`.
    """
    try:
        browser = pw.chromium.launch()
        browser.close()
    except Exception:
        # Print a clear one-line message, not a long stack trace
        shared_path = SHARED_BROWSERS_PATHS[0]
        msg = (
            f"Chromium not found. Run: PLAYWRIGHT_BROWSERS_PATH={shared_path} "
            f"uv run playwright install chromium (shared folder: {shared_path})"
        )
        print(msg)
        raise


def wait_for_expression(page, expression: str, timeout: float = 5.0) -> None:
    """Poll a JavaScript expression from Python until it is truthy.

    ``page.wait_for_function`` with a plain expression re-evaluates it with
    ``eval`` on every poll, and the site's CSP blocks that.
    """
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"Timed out waiting for: {expression}")
