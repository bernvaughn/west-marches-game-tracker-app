"""Shelf look: rarity band and text, big icon, corner details button (U513)."""

import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from accounts.design_tokens import contrast_ratio, read_tokens
from items.models import Item
from shops.models import ShopStock

pytestmark = pytest.mark.django_db

MAGIC = [
    ("common", "Common"),
    ("uncommon", "Uncommon"),
    ("rare", "Rare"),
    ("very_rare", "Very rare"),
    ("legendary", "Legendary"),
]


def shelf_body(login, player, club, shop, rarity):
    item = Item.objects.create(club=club, name="Widget", value_cp=100, rarity=rarity)
    ShopStock.objects.create(shop=shop, item=item, quantity=2)
    url = reverse("shops:detail", args=[club.slug, shop.id]) + "?view=shelves"
    return login(player).get(url).content.decode()


@pytest.mark.story("U513")
@pytest.mark.parametrize(("value", "label"), MAGIC)
def test_magic_item_shows_rarity_class_and_text(
    login, player, club, shop, always_open, value, label
):
    body = shelf_body(login, player, club, shop, value)
    assert f"wm-shelf-rarity--{value}" in body
    assert f'<span class="wm-shelf-item-rarity">{label}</span>' in body
    assert f"Widget, {label}, " in body


@pytest.mark.story("U513")
@pytest.mark.parametrize("value", ["fine", "special", ""])
def test_non_magic_item_has_no_rarity_band(login, player, club, shop, always_open, value):
    body = shelf_body(login, player, club, shop, value)
    assert "wm-shelf-rarity" not in body
    assert "wm-shelf-item-rarity" not in body.replace("wm-shelf-item-rarity {", "")


@pytest.mark.story("U513")
def test_details_corner_button_keeps_label(login, player, club, shop, always_open):
    body = shelf_body(login, player, club, shop, "rare")
    assert 'class="wm-shelf-info"' in body
    assert 'aria-label="Details for Widget"' in body


@pytest.mark.story("U513")
def test_rarity_colours_meet_contrast_and_icon_is_doubled():
    with open(finders.find("css/areas/shops.css"), encoding="utf-8") as fh:
        css = fh.read()
    light = css.split('[data-bs-theme="dark"] .wm-shelf')[0]
    colours = re.findall(r"--wm-shelf-rarity-[a-z-]+:\s*(#[0-9a-fA-F]{6});", light)
    assert len(colours) == 5
    surface = read_tokens()["--wm-surface-raised"]
    for colour in colours:
        assert contrast_ratio(colour, surface) >= 3
    assert "font-size: calc(var(--wm-text-lg) * 2);" in css
