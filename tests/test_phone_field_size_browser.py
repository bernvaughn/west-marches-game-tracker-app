"""Browser test: no text field is under 16px on a phone, so iOS does not zoom (U900)."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from scripts.flow_check_lib import fresh_demo_db, launch_browser, run_server
from scripts.screenshot_pages import ROLES
from scripts.screenshots import sign_in

pytestmark = [pytest.mark.browser, pytest.mark.story("U900")]

ROOT = Path(__file__).resolve().parent.parent

# Page names from scripts/screenshot_pages.py PAGES. A later page is one line.
FIELD_PAGES = (
    "characters-create",
    "characters-edit",
    "character-choices-alice",
    "rewards-request-new",
    "map-xp",
    "ledger-index",
    "play-sessions-create",
    "shops-detail-caravan",
    "play-sessions-calendar",
    "spells-list",
    "accounts-message-new",
)
SIZES = ((390, 844), (320, 568))

RESOLVE = """
import json, sys
import django
django.setup()
from scripts.screenshot_pages import PAGES, demo_objects, extra_fixtures
extra_fixtures(sys.argv[1])
demo = demo_objects()
wanted = json.loads(sys.argv[2])
by_name = {p.name: p for p in PAGES}
print(json.dumps({n: [by_name[n].role, by_name[n].url(demo)] for n in wanted}))
"""

SCAN = """() => {
  const textTypes = ['', 'text', 'search', 'email', 'url', 'tel', 'password', 'number',
    'date', 'time', 'datetime-local', 'month', 'week'];
  const out = {small: [], clipped: [], sideways: false};
  const label = el => el.tagName.toLowerCase() + (el.name ? '[name=' + el.name + ']' : '');
  for (const el of document.querySelectorAll('input, select, textarea')) {
    if (el.offsetParent === null || el.getBoundingClientRect().width === 0) continue;
    const type = el.tagName === 'INPUT' ? (el.getAttribute('type') || '').toLowerCase() : null;
    const size = parseFloat(getComputedStyle(el).fontSize);
    if ((type === null || textTypes.includes(type)) && size < 16) {
      out.small.push(label(el) + ' ' + size + 'px');
    }
    if (el.getBoundingClientRect().right > window.innerWidth + 0.5) {
      out.clipped.push(label(el));
    }
  }
  out.sideways = document.documentElement.scrollWidth > window.innerWidth;
  return out;
}"""


def test_fields_are_16px_and_fit_on_a_phone():
    failures = []
    with tempfile.TemporaryDirectory(prefix="field-size-") as td:
        env = fresh_demo_db(Path(td) / "demo.sqlite3")
        env["DJANGO_SECURE_SSL_REDIRECT"] = "0"
        out = subprocess.run(
            [sys.executable, "-c", RESOLVE, env["DEMO_PASSWORD"], json.dumps(FIELD_PAGES)],
            cwd=ROOT,
            env=env,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        resolved = json.loads(out.strip().splitlines()[-1])
        with run_server(env) as server, sync_playwright() as pw:
            browser, _ = launch_browser(pw)
            try:
                for width, height in SIZES:
                    contexts = {}
                    secrets = {}
                    for name in FIELD_PAGES:
                        role, path = resolved[name]
                        if role not in contexts:
                            contexts[role] = browser.new_context(
                                viewport={"width": width, "height": height},
                                has_touch=True,
                                is_mobile=True,
                            ).new_page()
                            sign_in(
                                contexts[role],
                                server.base_url,
                                ROLES[role],
                                env["DEMO_PASSWORD"],
                                secrets,
                            )
                        page = contexts[role]
                        page.goto(server.base_url + path, wait_until="networkidle")
                        found = page.evaluate(SCAN)
                        if width == 390 and found["small"]:
                            failures.append(f"{name} @{width}: under 16px: {found['small']}")
                        if found["sideways"]:
                            failures.append(f"{name} @{width}: scrolls sideways")
                        if found["clipped"]:
                            failures.append(f"{name} @{width}: clipped: {found['clipped']}")
                    for page in contexts.values():
                        page.context.close()
            finally:
                browser.close()
    assert not failures, "\n".join(failures)
