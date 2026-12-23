"""Sheet headings go down one step at a time and sheet landmarks have unique names."""

import re

import pytest
from bs4 import BeautifulSoup
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from player_characters import sheet_sections
from player_characters.models import Character
from tests.axe import assert_no_axe_violations
from tests.browser import session_cookie

TABS = ["overview", "abilities", "features", "spells", "inventory", "journal"]
PLAIN_TEMPLATE = "player_characters/tests/a11y_plain.html"
NAMED_TEMPLATE = "player_characters/tests/a11y_named.html"


@pytest.fixture
def aria(transactional_db):
    call_command("seed_demo", verbosity=0)
    return Character.objects.get(club__slug="demo", name="Aria Windrunner")


def _url(character, tab):
    url = reverse("characters:detail", args=["demo", character.pk])
    return url if tab == "overview" else f"{url}?tab={tab}"


def _soup(client, character, tab):
    client.force_login(character.owner.user)
    response = client.get(_url(character, tab))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content.decode(), "html.parser")
    for el in soup.select("[hidden], .modal, .dropdown-menu"):
        el.decompose()
    return soup


@pytest.mark.story("U889")
@pytest.mark.parametrize("tab", TABS)
def test_heading_levels_never_skip(client, aria, tab):
    soup = _soup(client, aria, tab)
    headings = soup.find_all(re.compile(r"^h[1-6]$"))
    assert headings
    previous = int(headings[0].name[1])
    for h in headings[1:]:
        level = int(h.name[1])
        assert level <= previous + 1, (
            f"{h.name} {h.get_text(' ', strip=True)!r} follows h{previous}"
        )
        previous = level


@pytest.mark.story("U889")
def test_fixed_headings_are_in_the_page(client, aria):
    for tab in TABS:
        soup = _soup(client, aria, tab)
        notices = [
            h for h in soup.find_all("h2") if h.get_text(" ", strip=True).endswith("Notices")
        ]
        assert notices, tab
    abilities = _soup(client, aria, "abilities")
    assert any(
        h.name == "h3" and h.get_text(strip=True).startswith("Max HP")
        for h in abilities.find_all(re.compile(r"^h[1-6]$"))
    )


@pytest.mark.story("U889")
@pytest.mark.parametrize("tab", TABS)
def test_landmark_names_are_unique(client, aria, tab):
    soup = _soup(client, aria, tab)
    names = []
    for section in soup.find_all("section"):
        if section.get("aria-label"):
            names.append(section["aria-label"].strip())
        elif section.get("aria-labelledby"):
            target = soup.find(id=section["aria-labelledby"])
            if target:
                names.append(target.get_text(" ", strip=True))
    assert len(names) == len(set(names)), names


def _with_templates():
    templates = [dict(t) for t in sheet_sections_settings()]
    options = dict(templates[0].get("OPTIONS", {}))
    loaders = list(
        options.get(
            "loaders",
            [
                "django.template.loaders.filesystem.Loader",
                "django.template.loaders.app_directories.Loader",
            ],
        )
    )
    loaders.insert(
        0,
        (
            "django.template.loaders.locmem.Loader",
            {
                PLAIN_TEMPLATE: "<p>plain</p>",
                NAMED_TEMPLATE: '<section aria-labelledby="x-h"><h2 id="x-h">Own</h2></section>',
            },
        ),
    )
    options["loaders"] = loaders
    templates[0]["OPTIONS"] = options
    templates[0].pop("APP_DIRS", None)
    return override_settings(TEMPLATES=templates)


def sheet_sections_settings():
    from django.conf import settings

    return settings.TEMPLATES


@pytest.mark.story("U889")
def test_wrapper_named_only_without_inner_name(client, aria):
    client.force_login(aria.owner.user)
    sheet_sections._clear_sections()
    try:
        with _with_templates():
            sheet_sections.register_sheet_section("plain_demo", 10, PLAIN_TEMPLATE, lambda r, c: {})
            sheet_sections.register_sheet_section("named_demo", 20, NAMED_TEMPLATE, lambda r, c: {})
            html = client.get(_url(aria, "overview")).content.decode()
    finally:
        sheet_sections._clear_sections()
        sheet_sections.restore_app_defaults()
    soup = BeautifulSoup(html, "html.parser")
    plain = soup.select_one('section[data-sheet-section="plain_demo"]')
    named = soup.select_one('section[data-sheet-section="named_demo"]')
    assert plain["aria-label"] == "Plain Demo"
    assert not named.has_attr("aria-label")
    for wrapper in (plain, named):
        assert "no-print" in wrapper["class"]


@pytest.mark.browser
@pytest.mark.story("U889")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1280])
def test_axe_heading_order_and_landmarks(transactional_db, live_server, width, scheme):
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(club__slug="demo", name="Aria Windrunner")
    session = session_cookie(character.owner.user)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844}, color_scheme=scheme)
        context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
        page = context.new_page()
        try:
            for tab in TABS:
                page.goto(live_server.url + _url(character, tab))
                page.wait_for_load_state("networkidle")
                assert_no_axe_violations(page, ["heading-order", "landmark-unique"])
        finally:
            browser.close()
