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
    AREA_JS,
    CSS_BUNDLE,
    GLOBAL_CSS,
    GLOBAL_JS,
    JS_AREAS,
    JS_BUNDLE,
    SHARED_AND_AREA,
    SHARED_CSS,
    SHARED_JS,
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
    positions = [js.index(f"/* {path} */\n") for path, _ in SHARED_JS]
    assert positions == sorted(positions)
    assert js.count("\n;\n") == len(SHARED_JS)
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
    for path, _ in SHARED_CSS + SHARED_JS:
        assert path in html


def test_no_bundle_links_every_file(tmp_path, settings):
    settings.STATIC_ROOT = tmp_path
    settings.DEBUG = False
    html = _render()
    assert "bundles/site" not in html
    assert '<link rel="stylesheet" href="/static/css/print.css' in html
    for path, _ in SHARED_CSS + SHARED_JS:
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
    assert len(re.findall(r"bundles/area-[a-z_]+\.css", html)) == 1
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


PICKER_URL = "/c/x/shops/manage/1/stock/new/"


def _urls(html, kind):
    return re.findall(rf'<script src="([^"]*area-{kind}[^"]*)"', html)


@pytest.mark.story("U972")
def test_every_script_is_shared_or_in_one_area():
    area_paths = [path for parts in AREA_JS.values() for path, _ in parts]
    assert len(area_paths) == len(set(area_paths))
    shared = {path for path, _ in SHARED_JS}
    for path, _ in GLOBAL_JS:
        assert (path in shared) != (path in area_paths), path
    order = [path for path, _ in GLOBAL_JS]
    assert [p for p, _ in SHARED_JS] == [p for p in order if p in shared]
    assert "js/item_picker.js" not in shared
    for areas in JS_AREAS.values():
        assert set(areas) <= set(AREA_JS)


@pytest.mark.story("U972")
def test_each_js_area_key_is_a_known_namespace_or_view():
    from django.urls import get_resolver

    resolver = get_resolver()
    namespaces = set(resolver.namespace_dict)
    for key in JS_AREAS:
        if ":" in key:
            namespace, name = key.split(":")
            assert namespace in namespaces, key
            assert name in resolver.namespace_dict[namespace][1].reverse_dict, key
        else:
            assert key in namespaces, key


@pytest.mark.story("U972")
def test_shared_js_file_holds_no_area_script(built):
    js = (built / JS_BUNDLE).read_text()
    assert "/* js/item_picker.js */" not in js
    assert "/* js/container_open.js */" not in js
    assert "/* pets/corral.js */" not in js
    assert "/* js/item_picker.js */" in (built / "bundles/area-picker.js").read_text()


@pytest.mark.story("U972")
def test_page_without_script_area_links_only_the_shared_script(built):
    html = _render()
    assert len(re.findall(r"bundles/site\.js\?v=", html)) == 1
    assert not _urls(html, "")


@pytest.mark.story("U972")
def test_area_pages_link_their_scripts_after_the_shared_one(built):
    html = _render("/c/x/characters/1/")
    site = html.index("bundles/site.js")
    assert site < html.index("bundles/area-picker.js") < html.index("bundles/area-sheet.js")
    assert "area-pets.js" not in html
    assert "area-picker.js" not in _render("/c/x/shops/")
    assert "bundles/area-picker.js" in _render(PICKER_URL)


@pytest.mark.story("U972")
def test_debug_links_area_script_sources_with_defer(built):
    with override_settings(DEBUG=True):
        html = _render(PICKER_URL)
        plain = _render("/c/x/shops/")
    assert re.search(r'<script src="[^"]*js/item_picker\.js[^"]*" defer>', html)
    assert "js/item_picker.js" not in plain


def _picker_gaps(client, demo):
    """Names of the pages that show an item picker but do not load its script."""
    from django.contrib.auth import get_user_model

    from scripts.screenshot_pages import PAGES, ROLES

    gaps, seen = [], []
    for page in PAGES:
        client.logout()
        if ROLES[page.role]:
            client.force_login(get_user_model().objects.get(email=ROLES[page.role]))
        follow = page.role in ("alice", "bob")
        response = client.get(page.url(demo), follow=follow)
        if response.status_code != 200:
            continue
        html = response.content.decode()
        fragments = [html]
        if page.modal_url:
            fragments.append(
                client.get(page.modal_url(demo), HTTP_HX_REQUEST="true").content.decode()
            )
        for href in sorted(set(re.findall(r'hx-get="([^"]+)"', html))):
            if href.startswith("/") and "{" not in href:
                reply = client.get(href, HTTP_HX_REQUEST="true")
                if reply.status_code == 200:
                    fragments.append(reply.content.decode())
        has_picker = any("data-item-picker" in f for f in fragments)
        if has_picker:
            seen.append(page.name)
            if "js/item_picker.js" not in html:
                gaps.append(page.name)
        elif page.name.startswith(("club-home-", "shops-detail-")):
            assert "js/item_picker.js" not in html, page.name
    return gaps, seen


@pytest.mark.story("U972")
def test_every_page_with_an_item_picker_loads_its_script(client, tmp_path, settings):
    from scripts.screenshot_pages import demo_objects, extra_fixtures

    call_command("seed_demo", verbosity=0)
    extra_fixtures()
    demo = demo_objects()
    settings.DEBUG = True
    gaps, seen = _picker_gaps(client, demo)
    assert len(seen) > 10
    assert gaps == []
