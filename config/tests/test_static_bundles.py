"""Tests for the combined CSS and JS bundles."""

import re

import pytest
from django.core.management import call_command
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import resolve

from config.static_bundles import (
    AREA_BY_NAMESPACE,
    AREA_CSS,
    CSS_BUNDLE,
    GLOBAL_CSS,
    GLOBAL_JS,
    JS_BUNDLE,
    SHARED_AND_AREA,
    SHARED_CSS,
    area_css_bundle,
)

pytestmark = [pytest.mark.story("U569"), pytest.mark.django_db]


@pytest.fixture
def built(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    call_command("collectstatic", "--noinput", verbosity=0)
    return tmp_path


def _render(url="/"):
    request = RequestFactory().get(url)
    if url != "/":
        request.resolver_match = resolve(url)
    return render_to_string("base.html", {}, request=request)


def test_css_bundle_keeps_order_and_wraps_print(built):
    css = (built / CSS_BUNDLE).read_text()
    positions = [css.index(f"/* {path} */\n") for path, _ in SHARED_CSS]
    assert positions == sorted(positions)
    assert "/* css/print.css */\n@media print {\n" in css


def test_css_urls_resolve_from_bundle_folder(built):
    css = (built / CSS_BUNDLE).read_text()
    assert 'url("../vendor/source-serif-4/' in css
    assert "url('../shops/buildings/inn.svg')" in (built / area_css_bundle("shops")).read_text()
    for name in [CSS_BUNDLE, *(area_css_bundle(a) for a in AREA_CSS)]:
        css = (built / name).read_text()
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
    for path, _ in SHARED_CSS + GLOBAL_JS:
        assert path in html


def test_no_bundle_links_every_file(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    html = _render()
    assert "bundles/site" not in html
    assert '<link rel="stylesheet" href="/static/css/print.css' in html
    for path, _ in SHARED_CSS + GLOBAL_JS:
        assert path in html


def test_dry_run_builds_nothing(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    call_command("collectstatic", "--noinput", "--dry-run", verbosity=0)
    assert not (tmp_path / CSS_BUNDLE).exists()


AREA_URLS = {
    "shops": "/c/x/shops/",
    "agent_access": "/c/x/agent/",
    "oauth2_provider": "/oauth/register/",
    "character_build": "/c/x/characters/1/abilities/",
    "play_tracker": "/c/x/play/characters/1/start/",
}


@pytest.mark.story("U972")
def test_every_style_file_is_shared_or_in_an_area():
    area_paths = [path for parts in AREA_CSS.values() for path, _ in parts]
    shared = {path for path, _ in SHARED_CSS}
    for path, _ in GLOBAL_CSS:
        assert path in shared or path in area_paths, path
        if path in shared and path in area_paths:
            assert path in SHARED_AND_AREA
    assert set(area_paths) <= {path for path, _ in GLOBAL_CSS}
    order = [path for path, _ in GLOBAL_CSS]
    for parts in AREA_CSS.values():
        indexes = [order.index(path) for path, _ in parts]
        assert indexes == sorted(indexes)
    assert set(AREA_BY_NAMESPACE.values()) <= set(AREA_CSS)


@pytest.mark.story("U972")
def test_each_namespace_has_a_test_url():
    assert set(AREA_URLS) == set(AREA_BY_NAMESPACE)


@pytest.mark.story("U972")
@pytest.mark.parametrize("namespace", sorted(AREA_BY_NAMESPACE))
def test_area_page_links_shared_and_own_file(built, namespace):
    area = AREA_BY_NAMESPACE[namespace]
    url = AREA_URLS[namespace]
    html = _render(url)
    assert len(re.findall(r"bundles/site\.css\?v=", html)) == 1
    assert len(re.findall(rf"bundles/area-{area}\.css\?v=", html)) == 1
    assert len(re.findall(r"bundles/area-", html)) == 1
    with override_settings(DEBUG=True):
        html = _render(url)
    for path, _ in AREA_CSS[area]:
        assert path in html
    for other, parts in AREA_CSS.items():
        if other != area:
            for path, _ in parts:
                if path not in SHARED_AND_AREA:
                    assert path not in html


@pytest.mark.story("U972")
def test_page_without_area_links_only_the_shared_file(built):
    html = _render()
    assert "bundles/area-" not in html
