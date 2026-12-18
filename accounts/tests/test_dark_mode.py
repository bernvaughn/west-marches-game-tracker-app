"""Dark mode contract (D1): tokens, print reset, head script and the menu switch."""

import pathlib
import re

import pytest
from django.urls import reverse

from accounts.design_tokens import contrast_ratio, read_print_tokens, read_tokens
from config.static_bundles import GLOBAL_JS

ROOT = pathlib.Path(__file__).resolve().parents[2]

# (foreground token, background token); every pair must pass 4.5:1 in dark.
TEXT_PAIRS = [
    ("text", "surface"),
    ("text", "surface-raised"),
    ("text", "surface-sunken"),
    ("text-muted", "surface"),
    ("text-muted", "surface-raised"),
    ("text-muted", "surface-sunken"),
    ("accent", "surface"),
    ("accent", "surface-raised"),
    ("accent", "surface-sunken"),
    ("on-accent", "accent"),
    ("on-accent", "accent-hover"),
    ("on-accent", "success"),
    ("on-accent", "danger"),
    ("on-accent", "warning"),
    ("on-accent", "info"),
    ("on-accent", "text-muted"),
    ("success", "surface"),
    ("success", "success-bg"),
    ("warning", "surface"),
    ("warning", "warning-bg"),
    ("danger", "surface"),
    ("danger", "danger-bg"),
    ("info", "surface"),
    ("info", "info-bg"),
    ("text", "neutral-bg"),
    ("coin-cp", "surface"),
    ("coin-cp", "surface-raised"),
    ("coin-sp", "surface"),
    ("coin-sp", "surface-raised"),
    ("coin-gp", "surface"),
    ("coin-gp", "surface-raised"),
    ("coin-pp", "coin-pp-bg"),
    ("coin-pp-text", "surface"),
    ("coin-pp-text", "surface-raised"),
    ("role-gm", "surface"),
    ("role-gm", "surface-raised"),
    ("role-admin", "surface"),
    ("role-admin", "surface-raised"),
    ("text", "notice-paper"),
    ("stamp-ready", "notice-paper"),
    ("stamp-done", "notice-paper"),
    ("chalk", "slate"),
    ("chalk-muted", "slate"),
    ("chalk-accent", "slate"),
    ("shop-slate-deep", "shop-slate-soft"),
]
PRESETS = ["parchment", "forest", "ember", "ocean", "violet", "slate"]
TEXT_PAIRS += [("on-accent", f"shop-{p}-deep") for p in PRESETS]
TEXT_PAIRS += [("text", f"shop-{p}-soft") for p in PRESETS]
TEXT_PAIRS += [("on-accent", "stall-deep"), ("text", "stall-soft")]


def _hex(tokens, name):
    value = tokens[f"--wm-{name}"]
    assert value.startswith("#"), f"--wm-{name} is {value!r}"
    return value


@pytest.mark.story("U612")
@pytest.mark.parametrize("fg,bg", TEXT_PAIRS)
def test_dark_text_pairs_pass_aa(fg, bg):
    tokens = read_tokens("dark")
    ratio = contrast_ratio(_hex(tokens, fg), _hex(tokens, bg))
    assert ratio >= 4.5, f"dark {fg} on {bg} is {ratio:.2f}:1"


@pytest.mark.story("U612")
def test_dark_platinum_chip_stands_out_from_the_page():
    tokens = read_tokens("dark")
    for page in ("surface", "surface-raised"):
        assert contrast_ratio(_hex(tokens, "coin-pp-bg"), _hex(tokens, page)) >= 3


@pytest.mark.story("U612")
def test_dark_block_sets_every_light_colour_token():
    light = read_tokens("light")
    dark = read_tokens("dark")
    for name, value in light.items():
        if value.startswith("#") and "-coin-dot-" not in name:
            assert dark[name] != value or name in {
                "--wm-coin-pp-text",
                "--wm-neutral",
                "--wm-chalk-accent",
            }, f"{name} has no dark value"
    assert read_tokens("light")["--wm-surface"] == "#fbf8f3"
    assert dark["--wm-surface"] != light["--wm-surface"]


def _props(css):
    return {n: v.strip() for n, v in re.findall(r"(--(?:wm|bs)-[a-z0-9-]+)\s*:\s*([^;]+);", css)}


@pytest.mark.story("U613")
def test_print_block_restores_every_light_value():
    css = (ROOT / "static" / "css" / "tokens.css").read_text()
    dark_start = css.index('\n[data-bs-theme="dark"]')
    dark = _props(css[dark_start : css.index("}", dark_start)])
    printed = _props(css[css.index("@media print", dark_start) :])
    light = _props(css[:dark_start])
    assert dark
    for name in dark:
        assert printed.get(name) == light[name], f"{name} does not print light"
    assert re.search(
        r'@media print\s*\{\s*\[data-bs-theme="dark"\]\s*\{\s*color-scheme:\s*light', css
    )
    assert read_print_tokens()["--wm-surface"] == read_tokens("light")["--wm-surface"]


@pytest.mark.story("U610")
@pytest.mark.django_db
def test_theme_script_loads_first_in_head_without_defer(client):
    html = client.get(reverse("login")).content.decode()
    head = html[: html.index("</head>")]
    tag = re.search(r"<script[^>]*js/theme\.js[^>]*>", head)
    assert tag, "theme.js is not in <head>"
    assert "defer" not in tag.group(0) and "async" not in tag.group(0)
    assert head.index(tag.group(0)) < head.index('rel="stylesheet"')
    assert "js/theme.js" not in GLOBAL_JS


@pytest.mark.story("U611")
@pytest.mark.django_db
def test_menu_has_a_labelled_theme_switch(club, club_admin, login):
    resp = login(club_admin).get(reverse("club_home", args=[club.slug]), follow=True)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert 'aria-labelledby="wm-theme-label"' in html
    assert re.search(r'id="wm-theme-label"[^>]*>Theme<', html)
    for value, label in (("auto", "Auto"), ("light", "Light"), ("dark", "Dark")):
        assert f'name="wm-theme" id="wm-theme-{value}" value="{value}"' in html
        assert f'for="wm-theme-{value}">{label}</label>' in html


@pytest.mark.story("U610")
@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
def test_theme_follows_device_and_switch_overrides(live_server, club, player):
    from django.test import Client
    from playwright.sync_api import sync_playwright

    http = Client()
    http.force_login(player)
    session_id = http.cookies["sessionid"].value
    url = live_server.url + reverse("club_home", args=[club.slug])
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(color_scheme="dark", viewport={"width": 1280, "height": 720})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(url)
            assert page.evaluate("document.documentElement.dataset.bsTheme") == "dark"
            page.evaluate("document.getElementById('wm-theme-light').click()")
            assert page.evaluate("document.documentElement.dataset.bsTheme") == "light"
            assert page.evaluate("localStorage.getItem('wm-theme')") == "light"
            page.reload()
            assert page.evaluate("document.documentElement.dataset.bsTheme") == "light"
            assert page.evaluate("document.getElementById('wm-theme-light').checked")
            page.evaluate("document.getElementById('wm-theme-auto').click()")
            assert page.evaluate("localStorage.getItem('wm-theme')") is None
            assert page.evaluate("document.documentElement.dataset.bsTheme") == "dark"
            page.evaluate("document.getElementById('wm-theme-dark').click()")
            page.emulate_media(media="print")
            surface = page.evaluate(
                "getComputedStyle(document.documentElement).getPropertyValue('--wm-surface')"
            )
            assert surface.strip() == "#fbf8f3"
        finally:
            browser.close()
