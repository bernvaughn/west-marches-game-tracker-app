"""The character sheet page prints without screen prompts (story U1044)."""

import re

import pytest
from django.urls import reverse

from player_characters.tests.characters.test_sheet_magic_slots import _make_slot

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1044")]


def _url(club, character, tab=None):
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    return f"{url}?tab={tab}" if tab else url


def _tag(html, marker):
    """Return the opening tag that holds `marker`."""
    match = re.search(r"<[^<>]*" + re.escape(marker) + r"[^<>]*>", html)
    assert match, marker
    return match.group(0)


def _get(login, player, club, character, tab=None):
    response = login(player).get(_url(club, character, tab))
    assert response.status_code == 200
    return response.content.decode()


def test_empty_boxes_and_prompts_are_hidden_in_print(club, login, player, character):
    character.description = ""
    character.save()
    _make_slot(character, state="open")
    html = _get(login, player, club, character)
    assert "no-print" in _tag(html, 'aria-labelledby="sheet-description"')
    assert "no-print" in _tag(html, 'aria-labelledby="sheet-items"')
    assert "no-print" not in _tag(html, 'aria-labelledby="sheet-magic-slots"')
    assert re.search(r'<span class="no-print">\s*<span[^>]*>Pick an item', html)
    assert 'wm-sheet-note d-none d-print-inline">Not chosen yet' in html


def test_empty_magic_slots_box_is_hidden_in_print(club, login, player, character):
    html = _get(login, player, club, character)
    assert "no-print" in _tag(html, 'aria-labelledby="sheet-magic-slots"')


def test_filled_description_prints(club, login, player, character):
    character.description = "A tall wanderer."
    character.save()
    html = _get(login, player, club, character)
    assert "no-print" not in _tag(html, 'aria-labelledby="sheet-description"')


@pytest.mark.browser
def test_printed_sheet_has_no_prompts(live_server, login, club, player, character):
    from playwright.sync_api import sync_playwright

    character.description = ""
    character.save()
    _make_slot(character, state="open")
    url = live_server.url + _url(club, character)
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            page.context.add_cookies([{"name": "sessionid", "value": session_id, "url": url}])
            page.route("**/todo-badges/**", lambda route: route.abort())
            assert page.goto(url).status == 200
            page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
            page.wait_for_load_state("networkidle")
            page.emulate_media(media="print")
            text = page.inner_text("body")
            for prompt in ("No description yet", "Pick an item", "No magic starting items"):
                assert prompt not in text
            assert "Not chosen yet" in text
            for paper in ("Letter", "A4"):
                assert page.pdf(format=paper).startswith(b"%PDF")
        finally:
            browser.close()
