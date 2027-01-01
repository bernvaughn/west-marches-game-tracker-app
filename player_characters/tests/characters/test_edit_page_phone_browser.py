"""Browser tests: the character edit page draft, save bar and Current lines.

Run with: pytest -m browser player_characters/tests/characters/test_edit_page_phone_browser.py
"""

import threading

import pytest
from playwright.sync_api import expect, sync_playwright

from player_characters.models import Character
from tests.browser import context_page, open_page, session_cookie

pytestmark = [pytest.mark.browser, pytest.mark.django_db(transaction=True)]


@pytest.fixture
def edit(club, player, character):
    character.level = 3
    character.save()
    return {
        "path": f"/c/{club.slug}/characters/{character.pk}/edit/",
        "cookie": session_cookie(player),
        "key": f"wm-draft:character-edit:{character.pk}:{player.pk}",
        "character": character,
    }


def stored(page, key):
    return page.evaluate("k => localStorage.getItem(k)", key)


def reload(page):
    with page.expect_navigation():
        page.reload()
    page.wait_for_load_state("networkidle")


@pytest.mark.story("U248101")
def test_draft_is_offered_on_return_and_hidden_from_another_person(live_server, edit, game_master):
    other_cookie = session_cookie(game_master)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"])
        try:
            page.fill("#id_name", "Aria the Bold")
            page.get_by_role("link", name="Cancel").click()
            page.wait_for_load_state("networkidle")
            page.goto(live_server.url + edit["path"])
            page.wait_for_load_state("networkidle")
            expect(page.locator("#id_name")).to_have_value("Aria the Bold")
            expect(page.get_by_text("Draft restored")).to_be_visible()
            second = context_page(browser, live_server, other_cookie)
            second.goto(live_server.url + edit["path"])
            assert second.locator("[data-wm-draft-banner]").count() == 0
            second.wait_for_load_state("networkidle")
            assert second.locator("#id_name").input_value() == "Aria"
        finally:
            browser.close()


@pytest.mark.story("U248101")
def test_draft_equal_to_saved_values_is_not_offered(live_server, edit):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"])
        try:
            page.fill("#id_name", "Aria the Bold")
            page.fill("#id_name", "Aria")
            assert stored(page, edit["key"]) is None
            reload(page)
            expect(page.locator("[data-wm-draft-banner]")).to_have_count(0)
        finally:
            browser.close()


@pytest.mark.story("U248101")
def test_a_good_save_clears_the_draft(live_server, edit):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"])
        try:
            page.fill("#id_name", "Aria the Bold")
            with page.expect_navigation():
                page.locator(".wm-save-bar button.btn-primary").click()
            page.wait_for_load_state("networkidle")
            page.goto(live_server.url + edit["path"])
            page.wait_for_load_state("networkidle")
            expect(page.locator("[data-wm-draft-banner]")).to_have_count(0)
            expect(page.locator("#id_name")).to_have_value("Aria the Bold")
            assert stored(page, edit["key"]) is None
        finally:
            browser.close()


@pytest.mark.story("U248101")
def test_a_draft_does_not_overwrite_a_field_the_player_did_not_edit(live_server, edit):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"])
        try:
            page.fill("#id_name", "Aria the Bold")
            change = threading.Thread(
                target=lambda: Character.objects.filter(pk=edit["character"].pk).update(level=5)
            )
            change.start()
            change.join()
            reload(page)
            expect(page.locator("#id_name")).to_have_value("Aria the Bold")
            expect(page.locator("#id_level")).to_have_value("5")
        finally:
            browser.close()


@pytest.mark.story("U248101")
def test_restored_other_class_shows_the_free_text_and_discard_hides_it(live_server, edit):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"])
        try:
            page.select_option("#id_char_class", "Other")
            expect(page.locator("#id_char_class_freetext")).to_be_visible()
            reload(page)
            expect(page.locator("#id_char_class")).to_have_value("Other")
            expect(page.locator("#id_char_class_freetext")).to_be_visible()
            page.get_by_role("button", name="Discard draft").click()
            expect(page.locator("#id_char_class_freetext")).to_be_hidden()
        finally:
            browser.close()


@pytest.mark.story("U248102")
def test_save_bar_stays_in_view_above_the_bottom_bar(live_server, edit):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"], width=375)
        try:
            save = page.locator(".wm-save-bar button.btn-primary")
            for y in (0, 1200):
                page.evaluate("y => window.scrollTo(0, y)", y)
                box = save.bounding_box()
                assert 0 <= box["y"] and box["y"] + box["height"] <= page.viewport_size["height"]
                bottom = page.locator(".wm-bottom-bar")
                if bottom.count() and bottom.first.is_visible():
                    assert box["y"] + box["height"] <= bottom.first.bounding_box()["y"] + 1
            last = page.locator("#id_description")
            last.evaluate("e => e.focus()")
            page.wait_for_timeout(2500)
            last_box = last.bounding_box()
            bar = page.locator(".wm-save-bar").bounding_box()
            assert last_box["y"] + last_box["height"] <= bar["y"] + 1
        finally:
            browser.close()


@pytest.mark.story("U248102")
def test_an_error_is_not_under_the_save_bar(live_server, edit):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"], width=375)
        try:
            page.fill("#id_name", "")
            page.evaluate("document.querySelector('#id_name').removeAttribute('required')")
            with page.expect_navigation():
                page.locator(".wm-save-bar button.btn-primary").click()
            page.wait_for_load_state("networkidle")
            error = page.locator(".invalid-feedback, .errorlist").first
            error.evaluate("e => e.scrollIntoView({ block: 'nearest' })")
            box = error.bounding_box()
            bar = page.locator(".wm-save-bar").bounding_box()
            assert box["y"] + box["height"] <= bar["y"] + 1
        finally:
            browser.close()


@pytest.mark.story("U248103")
def test_current_shows_only_for_a_changed_field_and_page_is_shorter(live_server, edit):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"], width=375)
        try:
            note = page.locator(".wm-field-pair:has(#id_level) .wm-field-current")
            expect(note).to_be_hidden()
            page.fill("#id_level", "4")
            expect(note).to_be_visible()
            page.fill("#id_level", "3")
            expect(note).to_be_hidden()
            with_js = page.evaluate("document.documentElement.scrollHeight")
            plain = context_page(
                browser, live_server, edit["cookie"], width=375, java_script_enabled=False
            )
            plain.goto(live_server.url + edit["path"])
            without_js = plain.evaluate("document.documentElement.scrollHeight")
            assert with_js < without_js
        finally:
            browser.close()


@pytest.mark.story("U248103")
@pytest.mark.parametrize("width", [375, 1280])
def test_nothing_scrolls_sideways(live_server, edit, width):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"], width=width)
        try:
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()


@pytest.mark.story("U248102")
@pytest.mark.parametrize(
    "field_id,value,setup",
    [
        pytest.param(
            "id_height_feet",
            "7",
            lambda page: (page.fill("#id_height_feet", ""), page.fill("#id_height_inches", "7")),
            id="feet",
        ),
        pytest.param(
            "id_level",
            "99",
            lambda page: page.evaluate(
                "document.querySelector('form.wm-edit-form, main form')"
                ".setAttribute('novalidate','')"
            ),
            id="level",
        ),
        pytest.param(
            "id_strength",
            "99",
            lambda page: page.evaluate(
                "document.querySelector('form.wm-edit-form, main form')"
                ".setAttribute('novalidate','')"
            ),
            id="strength",
        ),
        pytest.param(
            "id_weight_lb",
            "99999",
            lambda page: page.evaluate(
                "document.querySelector('form.wm-edit-form, main form')"
                ".setAttribute('novalidate','')"
            ),
            id="weight",
        ),
    ],
)
def test_errors_are_in_view_after_failed_save(live_server, edit, field_id, value, setup):
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, edit["cookie"], edit["path"], width=375)
        try:
            setup(page)
            page.fill(f"#{field_id}", value)
            page.locator(".wm-save-bar button.btn-primary").click()
            page.wait_for_load_state("networkidle")

            last = page.evaluate("window.scrollY")
            for _ in range(10):
                page.wait_for_timeout(200)
                current = page.evaluate("window.scrollY")
                if last == current:
                    break
                last = current

            field = page.locator(f"#{field_id}")
            error = page.locator(f"#{field_id}_error")
            save_bar_top = page.locator(".wm-save-bar").bounding_box()["y"]
            field_box = field.bounding_box()
            assert field_box["y"] >= 0
            assert field_box["y"] + field_box["height"] <= save_bar_top
            error_box = error.bounding_box()
            assert error_box["y"] >= 0
            assert error_box["y"] + error_box["height"] <= save_bar_top

            active_element_id = page.evaluate("document.activeElement.id")
            assert active_element_id == field_id

            page.evaluate("window.dispatchEvent(new Event('wheel'))")
            page.evaluate("document.body.style.paddingTop = '300px'")
            page.wait_for_timeout(300)
            new_scroll_y = page.evaluate("window.scrollY")
            assert new_scroll_y == last
        finally:
            browser.close()
