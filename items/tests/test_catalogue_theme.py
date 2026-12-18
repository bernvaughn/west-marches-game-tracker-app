import re
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from accounts.design_tokens import contrast_ratio, read_tokens
from core.area_themes import area_theme_failures

ROOT = ".wm-theme-catalogue"
CSS = "css/areas/catalogue.css"
PRESETS = ["parchment", "forest", "ember", "ocean", "violet", "slate"]
TEMPLATES = Path(__file__).resolve().parent.parent / "templates" / "items"


@pytest.mark.story("U619")
@pytest.mark.story("U622")
def test_theme_pairs_pass_in_light_and_dark():
    failures = area_theme_failures(
        "catalogue", CSS, ROOT, site_light=read_tokens(), site_dark=read_tokens("dark")
    )
    assert failures == []


@pytest.mark.story("U622")
@pytest.mark.parametrize("mode", ["light", "dark"])
def test_shop_presets_stay_readable(mode):
    tokens = read_tokens(mode)
    for name in [f"shop-{c}-soft" for c in PRESETS] + ["stall-soft"]:
        assert contrast_ratio(tokens["--wm-text"], tokens[f"--wm-{name}"]) >= 4.5, (mode, name)


@pytest.mark.story("U619")
@pytest.mark.story("U621")
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["index", "detail", "details_modal", "where_to_buy"])
def test_pages_carry_theme_root(club_admin_client, club, item, name):
    args = [club.slug] if name == "index" else [club.slug, item.pk]
    resp = club_admin_client.get(reverse(f"items:{name}", args=args))
    assert resp.status_code == 200
    assert "wm-themed wm-theme-catalogue" in resp.content.decode()


@pytest.mark.story("U619")
def test_colours_live_in_properties():
    text = Path(finders.find(CSS)).read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"[^{}]*\.wm-theme-catalogue\s*\{[^}]*\}", "", text)
    assert not re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(\s*\d", text)


@pytest.mark.story("U619")
@pytest.mark.parametrize("name", ["enchantments/_list.html", "_container_form.html"])
def test_no_bg_light(name):
    assert "bg-light" not in (TEMPLATES / name).read_text(encoding="utf-8")
