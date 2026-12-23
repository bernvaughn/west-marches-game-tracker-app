"""Tests for the small icon file."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.core.management import call_command
from django.template.loader import render_to_string

from config.icon_sprite import (
    EXTRA_ICONS,
    ICON_SPRITE,
    VENDOR_SPRITE,
    names_in_use,
    template_literal_names,
    vendor_symbols,
)

pytestmark = [pytest.mark.story("U972"), pytest.mark.django_db]


@pytest.fixture(scope="module")
def vendor():
    path = Path(django_settings.BASE_DIR) / "static" / VENDOR_SPRITE
    return path.read_text(encoding="utf-8")


@pytest.fixture
def built(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    call_command("collectstatic", "--noinput", verbosity=0)
    return tmp_path


def _icon(name="plus-lg"):
    return render_to_string("components/icon.html", {"name": name})


def test_every_template_and_extra_name_is_in_the_vendor_file(vendor):
    symbols = vendor_symbols(vendor)
    bad = {n: f for n, f in template_literal_names().items() if n not in symbols}
    bad.update({n: ["EXTRA_ICONS"] for n in EXTRA_ICONS if n not in symbols})
    assert not bad, f"Icons missing from the vendor file: {bad}"


def test_every_name_in_use_is_in_the_vendor_file(vendor):
    symbols = vendor_symbols(vendor)
    assert names_in_use(symbols) <= set(symbols)


def test_small_file_holds_the_icons_in_use(built, vendor):
    path = built / ICON_SPRITE
    assert path.exists()
    text = path.read_text(encoding="utf-8")
    ET.fromstring(text)
    held = set(vendor_symbols(text))
    expected = set(template_literal_names()) | set(EXTRA_ICONS)
    assert not expected - held, f"Missing from the small file: {sorted(expected - held)}"
    toast = (Path(django_settings.BASE_DIR) / "static/js/toast.js").read_text()
    assert "check-circle-fill" in toast
    assert {"check-circle-fill", "chevron-up", "x-lg"} <= held
    assert len(text) < 0.2 * len(vendor)


def test_menu_icons_are_in_the_small_file(built):
    from accounts.navigation import _entries

    held = set(vendor_symbols((built / ICON_SPRITE).read_text(encoding="utf-8")))
    menu = {e.icon for e in _entries if e.icon}
    assert menu
    assert menu <= held, sorted(menu - held)


def test_icon_uses_small_file_when_bundle_is_in_use(built):
    assert "bundles/icons.svg?v=" in _icon() and "#plus-lg" in _icon()


def test_icon_uses_vendor_file_in_debug(built, settings):
    settings.DEBUG = True
    assert "bootstrap-icons.svg" in _icon()
    assert "bundles/icons.svg" not in _icon()


def test_icon_uses_vendor_file_without_bundle(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    assert "bootstrap-icons.svg" in _icon()


def test_dry_run_writes_no_icon_file(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    call_command("collectstatic", "--noinput", "--dry-run", verbosity=0)
    assert not (tmp_path / ICON_SPRITE).exists()
