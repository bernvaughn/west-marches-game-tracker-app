"""Tests for the combined CSS and JS bundles."""

import re

import pytest
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings

from config.static_bundles import CSS_BUNDLE, GLOBAL_CSS, GLOBAL_JS, JS_BUNDLE

pytestmark = [pytest.mark.story("U569"), pytest.mark.django_db]


@pytest.fixture
def built(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    call_command("collectstatic", "--noinput", verbosity=0)
    return tmp_path


def _render():
    return render_to_string("base.html", {}, request=RequestFactory().get("/"))


def test_css_bundle_keeps_order_and_wraps_print(built):
    css = (built / CSS_BUNDLE).read_text()
    positions = [css.index(f"/* {path} */\n") for path, _ in GLOBAL_CSS]
    assert positions == sorted(positions)
    assert "/* css/print.css */\n@media print {\n" in css


def test_css_urls_resolve_from_bundle_folder(built):
    css = (built / CSS_BUNDLE).read_text()
    assert 'url("../vendor/source-serif-4/' in css
    assert "url('../shops/buildings/inn.svg')" in css
    for target in re.findall(r"url\(\s*['\"]?((?:\.\./)[^'\")#?]+)", css):
        assert (built / "bundles" / target).resolve().exists(), target


def test_js_bundle_keeps_order_and_ends_parts(built):
    js = (built / JS_BUNDLE).read_text()
    positions = [js.index(f"/* {path} */\n") for path, _ in GLOBAL_JS]
    assert positions == sorted(positions)
    assert js.count("\n;\n") == len(GLOBAL_JS)
    assert js.endswith(";\n")


def test_page_links_one_css_and_one_js_bundle(built):
    html = _render()
    assert len(re.findall(r"bundles/site\.css\?v=", html)) == 1
    assert len(re.findall(r"bundles/site\.js\?v=", html)) == 1
    assert "js/modal.js" not in html
    assert "css/tokens.css" not in html
    assert "bootswatch-5.3.3/journal/bootstrap.min.css" in html
    assert "bootstrap.bundle.min.js" in html


def test_debug_links_every_file(built):
    with override_settings(DEBUG=True):
        html = _render()
    assert "bundles/site" not in html
    for path, _ in GLOBAL_CSS + GLOBAL_JS:
        assert path in html


def test_no_bundle_links_every_file(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    html = _render()
    assert "bundles/site" not in html
    assert '<link rel="stylesheet" href="/static/css/print.css' in html
    for path, _ in GLOBAL_CSS + GLOBAL_JS:
        assert path in html


def test_dry_run_builds_nothing(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    call_command("collectstatic", "--noinput", "--dry-run", verbosity=0)
    assert not (tmp_path / CSS_BUNDLE).exists()
