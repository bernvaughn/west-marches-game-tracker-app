"""Browser tests: checkboxes, radios and switches are at least 24x24 px (WCAG 2.2 target size).

Run with: uv run pytest -m browser scripts/test_control_target_size.py
"""

import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from scripts.flow_check_lib import fresh_demo_db, launch_browser, login, run_server
from tests.axe import assert_no_axe_violations, axe_violations

PAGES = (
    "/c/demo/items/",
    "/c/demo/ledger/",
    "/c/demo/characters/1/choices/",
    "/c/demo/characters/bulk-award/",
    "/c/demo/characters/1/?tab=inventory",
)
SIZE_PAGES = (*PAGES, "/c/demo/accounts/settings/")
WIDTHS = (390, 1280)

_MEASURE = """() => ({
  controls: [...document.querySelectorAll('input.form-check-input')]
    .filter(el => el.offsetParent !== null)
    .map(el => {
      const r = el.getBoundingClientRect();
      return {id: el.id || el.name, w: r.width, h: r.height, sw: !!el.closest('.form-switch')};
    }),
  history: [...document.querySelectorAll('td > a.small')]
    .filter(a => a.textContent.trim() === 'History' && a.offsetParent !== null)
    .map(a => a.getBoundingClientRect().height),
  scrollWidth: document.documentElement.scrollWidth,
  innerWidth: window.innerWidth,
})"""


def _run(width, body, color_scheme="light"):
    with tempfile.TemporaryDirectory(prefix="control-size-") as td:
        env = fresh_demo_db(Path(td) / "demo.sqlite3")
        with run_server(env) as server, sync_playwright() as pw:
            browser, _ = launch_browser(pw)
            try:
                context = browser.new_context(
                    viewport={"width": width, "height": 800}, color_scheme=color_scheme
                )
                page = context.new_page()
                login(page, server.base_url, "gm", env.get("DEMO_PASSWORD"))
                body(page, server.base_url)
                context.close()
            finally:
                browser.close()


@pytest.mark.browser
@pytest.mark.story("U887")
@pytest.mark.parametrize("width", WIDTHS)
def test_controls_are_24px(width):
    def body(page, base):
        for url in SIZE_PAGES:
            page.goto(f"{base}{url}", wait_until="networkidle")
            m = page.evaluate(_MEASURE)
            assert m["scrollWidth"] <= m["innerWidth"], (url, m["scrollWidth"])
            for c in m["controls"]:
                assert c["w"] >= 23.5 and c["h"] >= 23.5, (url, c)
                if c["sw"]:
                    assert c["w"] >= 47.5, (url, c)
            for h in m["history"]:
                assert h >= 24, (url, h)

    _run(width, body)


@pytest.mark.browser
@pytest.mark.story("U887")
@pytest.mark.parametrize("scheme", ("light", "dark"))
@pytest.mark.parametrize("width", WIDTHS)
def test_no_target_size_violation(width, scheme):
    def body(page, base):
        for url in PAGES:
            page.goto(f"{base}{url}", wait_until="networkidle")
            if "tab=inventory" not in url:
                assert_no_axe_violations(page, ["target-size"])
                continue
            # The Inventory tab also has .wm-note-pill, which task A5 owns. Check only
            # checkbox, radio, switch and History nodes here.
            bad = [
                f"{node['target']} {node['html']}"
                for v in axe_violations(page, ["target-size"])
                for node in v["nodes"]
                if "form-check-input" in node["html"] or ">History<" in node["html"]
            ]
            assert not bad, "target-size:\n" + "\n".join(bad)

    _run(width, body, scheme)


@pytest.mark.browser
@pytest.mark.story("U887")
@pytest.mark.parametrize("width", WIDTHS)
def test_feature_help_line_starts_under_label(width):
    def body(page, base):
        page.goto(f"{base}/c/demo/accounts/settings/#features", wait_until="networkidle")
        info = page.evaluate(
            """() => {
              const help = document.querySelector('.wm-feature-hides');
              const label = help.previousElementSibling.querySelector('label');
              const range = document.createRange();
              range.selectNodeContents(label);
              return {help: help.getBoundingClientRect().left
                + parseFloat(getComputedStyle(help).paddingLeft),
                label: range.getBoundingClientRect().left};
            }"""
        )
        assert abs(info["help"] - info["label"]) <= 1, info

    _run(width, body)
