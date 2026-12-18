"""Shops theme: market street (U617), plain print (U621), readable text (U622)."""

import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from accounts.design_tokens import contrast_ratio, read_tokens
from core.area_themes import area_theme_failures, theme_blocks

pytestmark = pytest.mark.django_db

SHOPS_CSS = "css/areas/shops.css"
RARITIES = ("common", "uncommon", "rare", "very-rare", "legendary")


def read_css(name):
    with open(finders.find(name), encoding="utf-8") as fh:
        return re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S)


@pytest.mark.story("U617")
@pytest.mark.story("U622")
def test_shops_theme_contrast():
    failures = area_theme_failures(
        "shops", SHOPS_CSS, ".wm-theme-shops", site_dark=read_tokens("dark")
    )
    assert failures == []


@pytest.mark.story("U622")
def test_site_text_and_rarity_colours_read_on_the_panel():
    light, dark = theme_blocks(read_css(SHOPS_CSS), ".wm-theme-shops")
    css = read_css(SHOPS_CSS)
    for mode, values, tokens, selector in (
        ("light", light, read_tokens(), ".wm-shelf"),
        ("dark", dark, read_tokens("dark"), '[data-bs-theme="dark"] .wm-shelf'),
    ):
        rarity = {
            f"--wm-shelf-rarity-{name}": value
            for name in RARITIES
            for value in [
                re.search(
                    rf"{re.escape(selector)} \{{[^}}]*--wm-shelf-rarity-{name}:\s*(#\w+)", css
                ).group(1)
            ]
        }
        assert len(rarity) == 5
        for bg in ("surface", "panel"):
            assert contrast_ratio(tokens["--wm-text"], values[bg]) >= 4.5, (mode, bg)
            for name, colour in rarity.items():
                assert contrast_ratio(colour, values["panel"]) >= 4.5, (mode, name)
    assert contrast_ratio("#f4a3b5", "#3a1a22") >= 4.5
    assert contrast_ratio("#9f1239", "#ffe4e6") >= 4.5


@pytest.mark.story("U617")
@pytest.mark.story("U621")
def test_shop_page_has_panel_awning_and_sign(login, player, club, shop, always_open):
    body = login(player).get(reverse("shops:detail", args=[club.slug, shop.pk])).content.decode()
    assert "wm-themed wm-theme-shops" in body
    assert '<div class="wm-shop-awning wm-themed-decor" aria-hidden="true">' in body
    assert re.search(r'<p class="wm-shop-sign wm-themed-decor" aria-hidden="true">', body)
    assert 'id="stock" class="wm-shop-counter"' in body


@pytest.mark.story("U617")
@pytest.mark.story("U621")
def test_town_page_has_panel(login, player, club, shop, always_open):
    body = login(player).get(reverse("shops:index", args=[club.slug])).content.decode()
    assert "wm-themed wm-theme-shops" in body
    assert "wm-shop-awning wm-themed-decor" in body
    assert '<ul class="wm-street" aria-label="Town">' in body


@pytest.mark.story("U617")
def test_player_stall_has_panel(login, player, club, character, item):
    character.shop_open = True
    character.save()
    url = reverse("shops:player_shop", args=[club.slug, character.pk])
    body = login(player).get(url).content.decode()
    assert "wm-themed wm-theme-shops" in body
    assert "wm-shop-sign wm-themed-decor" in body


@pytest.mark.story("U617")
@pytest.mark.parametrize("name", ["css/areas/shops.css", "css/areas/town_scene.css"])
def test_colours_live_in_properties(name):
    for line in read_css(name).splitlines():
        if re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(\s*\d", line):
            decls = [
                d for d in line.split(";") if re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(\s*\d", d)
            ]
            assert all(re.search(r"(^|[{\s])--[\w-]+\s*:", d) for d in decls), line
