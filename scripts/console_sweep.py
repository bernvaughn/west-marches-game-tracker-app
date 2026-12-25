"""Sweep every demo page for browser problems.

Usage:
    uv run python scripts/console_sweep.py [--pages 'shops-*']
        [--width 1280 | --widths 1920,1280,768,390 | --audit]

The tool builds a fresh SQLite database, runs `seed_demo`, starts the dev server
and visits each page in `screenshot_pages.py` as its role. It also opens every
modal trigger (`[data-app-modal]`) on the page. It records console errors and
warnings (including `htmx:*`), uncaught page errors, failed requests, 4xx/5xx
responses and server-log errors. It prints one line per problem and exits 1
if it found any.

Browser setup (no root): see the wiki page `testing/browser-checks-without-root`.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent

# Configure shared browser environment before importing Playwright
sys.path.insert(0, str(ROOT))
from scripts.browser_env import check_browser, use_shared_browser, wait_for_expression  # noqa: E402

use_shared_browser()

from scripts.screenshot_pages import PAGE_ACTIONS  # noqa: E402
from scripts.screenshots import (  # noqa: E402
    AUDIT_WIDTHS,
    HEIGHTS,
    _act,
    _free_port,
    _wait_for,
    parse_demo_password,
    parse_widths,
    sign_in,
    two_factor_detour,
)

MAX_MODALS = 12
LOG_MARKERS = ("Traceback", "Internal Server Error", " ERROR ", "Not Found:", "Bad Request:")


def _login(browser, base, email, password, width, secrets):
    ctx = browser.new_context(viewport={"width": width, "height": HEIGHTS.get(width, 800)})
    if email:
        pg = ctx.new_page()
        sign_in(pg, base, email, password, secrets)
        if "/accounts/login/" in pg.url:
            raise RuntimeError(f"login failed for {email}")
        pg.close()
    return ctx


def _watch(page, problems, label):
    def add(kind, text):
        problems.append(f"{label}: {kind}: {text}")

    page.on(
        "console",
        lambda m: (
            add("console." + m.type, f"{m.text} ({m.location.get('url', '')})")
            if m.type in ("error", "warning")
            else None
        ),
    )
    page.on("pageerror", lambda e: add("pageerror", str(e)))
    # A reload between pop-ups cancels the open badge poll. That is not a fault.
    page.on(
        "requestfailed",
        lambda r: (
            add("request failed", f"{r.url} {r.failure}")
            if "ERR_ABORTED" not in str(r.failure)
            else None
        ),
    )
    page.on("response", lambda r: add("http", f"{r.status} {r.url}") if r.status >= 400 else None)


def _wait_modal(page, problems, label, what) -> bool:
    """Wait for the shared modal to show content, then close it with Escape."""
    try:
        page.wait_for_selector("#app-modal.show", timeout=5000)
        wait_for_expression(
            page,
            "document.querySelector('#app-modal .modal-content').children.length > 0",
            timeout=5.0,
        )
    except Exception as exc:
        problems.append(f"{label}: {what} did not open: {type(exc).__name__}")
        return False
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    return True


def _open_modals(page, base, path, problems, label):
    """Open each modal trigger on a freshly loaded page, then close it."""
    # One trigger per URL shape: `/shops/1/sell/5/` and `/shops/1/sell/6/` count as one.
    keys = page.eval_on_selector_all(
        "[data-app-modal]:not([hx-post])",
        "els => els.map(e => (e.getAttribute('hx-get') || e.getAttribute('href') || '')"
        ".replace(/[0-9]+/g, 'N'))",
    )
    first = {}
    for i, key in enumerate(keys):
        first.setdefault(key, i)
    opened = False
    for i in sorted(first.values())[:MAX_MODALS]:
        if opened:
            page.goto(base + path, wait_until="networkidle")
        trigger = page.locator("[data-app-modal]:not([hx-post])").nth(i)
        if not trigger.is_visible():
            continue
        trigger.dispatch_event("click")  # SVG tiles can overlap, so a real click may miss
        opened = _wait_modal(page, problems, label, f"modal {i}") or opened
    # The sell confirm modal opens from a form post, not a [data-app-modal] link.
    # Submit the first sell form only; never submit the confirm form, so the seed stays put.
    if page.locator("form.wm-sell-form").count():
        if opened:
            page.goto(base + path, wait_until="networkidle")
        # Fill the max quantity: one above the junk count opens the confirm modal. A smaller
        # one sells at once, which would change the seed.
        form = page.locator("form.wm-sell-form").first
        qty = form.locator("input[type=number]").first
        qty.fill(qty.get_attribute("max") or "1")
        form.locator("[type=submit]").first.click()
        _wait_modal(page, problems, label, "sell confirm modal")


def sweep(pages_glob="*", width=1280, widths=None) -> list[str]:
    """Return a list of problem strings. An empty list means a clean sweep."""
    tmp = Path(tempfile.mkdtemp(prefix="sweep-db-"))
    env = {
        **os.environ,
        "DATABASE_PATH": str(tmp / "db.sqlite3"),
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": "1",
        # Turn off rate limits on the throwaway sweep server so the audit does
        # not hit login/password rate limits at later widths.
        "RATELIMIT_LOGIN_ATTEMPTS": "100000",
        "RATELIMIT_PASSWORD_ATTEMPTS": "100000",
        "RATELIMIT_OAUTH_TOKEN_ATTEMPTS": "100000",
        "RATELIMIT_MCP_ATTEMPTS": "100000",
        # The dev server is HTTP-only; disable SSL redirect so urlopen and
        # Playwright can reach it over plain http on the throwaway server.
        "DJANGO_SECURE_SSL_REDIRECT": "0",
    }
    demo_password = None
    for cmd in ("migrate", "seed_demo"):
        result = subprocess.run(
            [sys.executable, "manage.py", cmd],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        if cmd == "seed_demo":
            demo_password = parse_demo_password(result.stdout)
    if not demo_password:
        raise RuntimeError("Failed to extract demo password from seed_demo output")
    env["DEMO_PASSWORD"] = demo_password
    # Resolve every URL before Playwright starts: its event loop blocks ORM calls.
    resolve = subprocess.run(
        [
            sys.executable,
            "-c",
            "import django, json, os;django.setup();"
            "from scripts.screenshot_pages import PAGES, ROLES, demo_objects, extra_fixtures;"
            "pw=os.environ.get('DEMO_PASSWORD');extra_fixtures(pw);d=demo_objects();"
            "print(json.dumps([{p.name:p.url(d) for p in PAGES}, ROLES]))",
        ],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    import json

    urls, ROLES = json.loads(resolve.stdout.strip().splitlines()[-1])
    from scripts.screenshot_pages import PAGES

    pages = [p for p in PAGES if fnmatch.fnmatch(p.name, pages_glob)]
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    log_path = tmp / "server.log"
    problems: list[str] = []
    with open(log_path, "w") as log:
        server = subprocess.Popen(
            [sys.executable, "manage.py", "runserver", "--noreload", f"127.0.0.1:{port}"],
            cwd=ROOT,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            _wait_for(f"{base}/accounts/login/", server)
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                check_browser(pw)
                browser = pw.chromium.launch()
                secrets: dict[str, str] = {}
                for w in widths or (width,):
                    contexts = {}
                    for p in pages:
                        if p.role not in contexts:
                            contexts[p.role] = _login(
                                browser, base, ROLES[p.role], demo_password, w, secrets
                            )
                        if widths and p.audit_widths and w not in p.audit_widths:
                            continue
                        page = contexts[p.role].new_page()
                        if w not in p.widths:
                            # A page declared for other widths (phone-only control) runs at its own.
                            page.set_viewport_size(
                                {"width": p.widths[0], "height": HEIGHTS.get(p.widths[0], 800)}
                            )
                        label = f"{p.name} ({p.role})" + (
                            f" @{w}" if widths and len(widths) > 1 else ""
                        )
                        _watch(page, problems, label)
                        try:
                            resp = page.goto(base + urls[p.name], wait_until="networkidle")
                            if two_factor_detour(page.url, base + urls[p.name]):
                                path = urlsplit(page.url).path
                                problems.append(f"{label}: two-factor {path}")
                            elif resp is None or resp.status != 200:
                                problems.append(f"{label}: status {resp.status if resp else None}")
                            else:
                                if p.action in PAGE_ACTIONS:
                                    _act(page, p.action)
                                _open_modals(page, base, urls[p.name], problems, label)
                        except Exception as exc:
                            problems.append(f"{label}: {type(exc).__name__}: {exc}")
                        finally:
                            page.close()
                    for ctx in contexts.values():
                        ctx.close()
                browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)
    for line in log_path.read_text().splitlines():
        if any(m in line for m in LOG_MARKERS):
            problems.append(f"server log: {line}")
    shutil.rmtree(tmp, ignore_errors=True)
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pages", default="*")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--width", type=int, default=1280)
    group.add_argument("--widths", type=parse_widths, help="comma list, e.g. 1920,1280,768,390")
    group.add_argument("--audit", action="store_true", help="the same as the audit widths")
    args = ap.parse_args()
    problems = sweep(args.pages, args.width, AUDIT_WIDTHS if args.audit else args.widths)
    for line in problems:
        print(line)
    print(f"Done: {len(problems)} problem(s).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
