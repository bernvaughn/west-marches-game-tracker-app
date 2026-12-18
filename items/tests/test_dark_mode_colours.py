import re
from pathlib import Path

import pytest
from django.urls import reverse

from accounts.design_tokens import contrast_ratio

CSS = Path(__file__).resolve().parents[2] / "static" / "css" / "components.css"
COLOURS = ["red", "orange", "gold", "green", "teal", "blue", "purple", "pink"]


def _pill(selector_prefix: str, colour: str) -> tuple[str, str]:
    css = CSS.read_text()
    match = re.search(
        rf"{re.escape(selector_prefix)}\.wm-trait--{colour} \{{ background: (#\w+); color: (#\w+);",
        css,
    )
    assert match, f"no rule for {colour}"
    return match.group(2), match.group(1)


@pytest.mark.story("U614")
@pytest.mark.parametrize("colour", COLOURS)
def test_tag_pills_pass_contrast_in_light_and_dark(colour):
    assert contrast_ratio(*_pill("", colour)) >= 4.5
    assert contrast_ratio(*_pill('[data-bs-theme="dark"] ', colour)) >= 4.5


@pytest.mark.story("U614")
def test_dark_tag_pill_rules_sit_inside_screen_media():
    css = CSS.read_text()
    first = css.index('[data-bs-theme="dark"] .wm-trait--red')
    start = css.rindex("@media", 0, first)
    assert css[start:first].strip() == "@media screen {"
    block = css[first : css.index("\n}\n", first)]
    for colour in COLOURS:
        assert f'[data-bs-theme="dark"] .wm-trait--{colour}' in block
    assert css.count('[data-bs-theme="dark"] .wm-trait--') == len(COLOURS)


@pytest.mark.story("U614")
def test_enchantment_list_rarity_badge_uses_a_real_class(login, club, club_admin):
    from items.models import Enchantment

    Enchantment.objects.create(club=club, name_pattern="of Embers", rarity="rare")
    page = login(club_admin).get(reverse("items:enchantments", args=[club.slug]))
    body = page.content.decode()
    assert "wm-badge wm-badge--neutral" in body
    assert "Rare" in body
    assert "bg-rare" not in body


@pytest.mark.browser
@pytest.mark.story("U614")
def test_coin_rarity_and_tag_colours_pass_contrast(live_server, login, site_admin):
    from playwright.sync_api import sync_playwright

    from shops.tests.test_town_page import _contrast_ratio

    session_id = login(site_admin).cookies["sessionid"].value
    samples = [f"wm-trait wm-trait--{c}" for c in COLOURS] + [
        "badge bg-secondary-subtle text-secondary-emphasis",
        "badge bg-secondary",
        "badge bg-success",
        "badge bg-info",
        "badge bg-primary",
        "badge bg-danger",
        "badge text-bg-info",
        "badge text-bg-success",
    ]
    measure = """(sel) => {
      const els = [...document.querySelectorAll(sel)];
      return els.map((el) => {
        let bg = null;
        for (let n = el; n; n = n.parentElement) {
          const c = getComputedStyle(n).backgroundColor;
          if (c !== 'rgba(0, 0, 0, 0)' && c !== 'transparent') { bg = c; break; }
        }
        return [el.className, getComputedStyle(el).color, bg || 'rgb(255, 255, 255)'];
      });
    }"""
    selectors = (
        ".coin-cp, .coin-sp, .coin-gp, .coin-pp, .wm-coin-input .wm-coin-label, "
        "[class*='wm-badge--'], .wm-sample"
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 1000, "height": 900})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}{reverse('site_design')}")
            page.evaluate(
                "(classes) => { for (const c of classes) {"
                " const s = document.createElement('span');"
                " s.className = c + ' wm-sample'; s.textContent = 'Sample';"
                " document.querySelector('main, body').appendChild(s); } }",
                samples,
            )
            for scheme in ("light", "dark"):
                page.emulate_media(color_scheme=scheme)
                page.evaluate(f"document.documentElement.setAttribute('data-bs-theme', '{scheme}')")
                rows = page.evaluate(measure, selectors)
                assert len(rows) >= len(samples) + 4
                for name, color, background in rows:
                    ratio = _contrast_ratio(color, background)
                    assert ratio >= 4.5, f"{scheme} {name}: {ratio:.2f}:1"
        finally:
            browser.close()
