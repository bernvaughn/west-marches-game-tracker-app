"""Exercise the Adjust XP dialog through the character pages and its htmx URL."""

from contextlib import contextmanager

import pytest
from django.urls import reverse

from player_characters.models import Character
from rewards.models import SelfXP
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U864")]
HTMX = {"HTTP_HX_REQUEST": "true"}


def _url(character, view):
    return reverse(f"characters:{view}", args=[character.club.slug, character.pk])


@pytest.mark.parametrize(
    ("level", "xp", "expected"),
    [
        (1, 100, ["100 XP", "Level 1 starts at", "0 XP", "Level 2 starts at", "300 XP", "200 XP"]),
        (
            5,
            8000,
            [
                "8,000 XP",
                "Level 5 starts at",
                "6,500 XP",
                "Level 6 starts at",
                "14,000 XP",
                "6,000 XP",
            ],
        ),
        (20, 355000, ["355,000 XP", "Level 20 starts at", "Max level"]),
        (None, 6500, ["Level 5 starts at", "Level 6 starts at", "7,500 XP"]),
    ],
)
def test_modal_standing(login, player, character, level, xp, expected):
    Character.objects.filter(pk=character.pk).update(level=level, xp=xp)
    response = login(player).get(_url(character, "xp_adjust"), **HTMX)
    assert response.status_code == 200
    for text in expected:
        assert text.encode() in response.content


def test_blank_xp_offers_only_set_with_base_xp(login, player, character):
    Character.objects.filter(pk=character.pk).update(level=5, xp=None)
    content = login(player).get(_url(character, "xp_adjust"), **HTMX).content
    assert b"No XP yet" in content
    assert b'value="set" id="xp-set" checked' in content
    assert b'value="6500"' in content
    assert b"New total: 6,500 XP" in content
    assert b'value="add"' not in content
    assert b'value="subtract"' not in content


@pytest.mark.parametrize(
    ("xp", "action", "amount", "expected"),
    [
        (275, "add", 25, "New total: 300 XP"),
        (275, "add", 25, "Unlocks level up to 2"),
        (275, "subtract", 276, "XP cannot go below 0."),
        (10_000_000, "add", 1, "Total XP would exceed 10,000,000."),
    ],
)
def test_preview_does_not_save(login, player, character, xp, action, amount, expected):
    Character.objects.filter(pk=character.pk).update(level=1, xp=xp)
    response = login(player).get(
        _url(character, "xp_adjust"), {"action": action, "amount": amount}, **HTMX
    )
    assert response.status_code == 200
    assert expected.encode() in response.content
    character.refresh_from_db()
    assert character.xp == xp
    assert not SelfXP.objects.filter(character=character).exists()


def test_htmx_save_error_preserves_input_and_success_updates_edit(login, player, character):
    Character.objects.filter(pk=character.pk).update(level=1, xp=275)
    client = login(player)
    url = _url(character, "xp_adjust")
    edit = _url(character, "edit")
    response = client.post(url, {"action": "subtract", "amount": 300, "next": edit}, **HTMX)
    assert response.status_code == 200
    assert b"XP cannot go below 0." in response.content
    assert b'value="300"' in response.content
    assert b'value="subtract" id="xp-subtract" checked' in response.content
    response = client.post(url, {"action": "set", "amount": 300, "next": edit}, **HTMX)
    assert response.status_code == 200
    assert "HX-Redirect" not in response.headers
    assert response.headers["HX-Retarget"] == "#edit-xp-total"
    assert "appModalClose" in response.headers["HX-Trigger"]
    assert b"XP: 300" in response.content
    character.refresh_from_db()
    assert (character.xp, character.level) == (300, 1)


@pytest.mark.parametrize(
    ("actor", "state"),
    [
        ("other_player", {}),
        ("player", {"died_on": "2026-01-01"}),
        ("player", {"archived_at": "2026-01-01T00:00:00Z"}),
    ],
)
def test_adjustment_hidden_and_modal_denied(login, character, request, actor, state):
    Character.objects.filter(pk=character.pk).update(level=1, xp=0, **state)
    client = login(request.getfixturevalue(actor))
    assert b"Adjust XP" not in client.get(_url(character, "detail")).content
    assert client.get(_url(character, "xp_adjust"), **HTMX).status_code == 403


def test_edit_opens_dialog_and_ignores_posted_xp(login, player, character):
    Character.objects.filter(pk=character.pk).update(level=1, xp=275)
    client = login(player)
    edit = _url(character, "edit")
    response = client.get(edit)
    assert response.status_code == 200
    assert b"Adjust XP" in response.content
    assert b'name="xp"' not in response.content

    response = client.post(edit, {"name": "Edited", "level": 1, "xp": 500})
    assert response.status_code == 302
    character.refresh_from_db()
    assert (character.name, character.xp) == ("Edited", 275)


@contextmanager
def _chromium_page(width, server_url, session):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies([{"name": "sessionid", "value": session, "url": server_url}])
            yield context.new_page()
        finally:
            browser.close()


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_edit_adjustment_preserves_unsaved_name(width, live_server, login, player, character):
    from playwright.sync_api import expect

    Character.objects.filter(pk=character.pk).update(level=1, xp=275)
    session = login(player).cookies["sessionid"].value
    url = live_server.url + _url(character, "edit")
    original_name = character.name
    with _chromium_page(width, live_server.url, session) as page:
        page.goto(url)
        name = page.locator("#id_name")
        name.fill("Unsaved name")
        page.get_by_role("link", name="Adjust XP").click()
        modal = page.locator("#app-modal .modal-dialog > .modal-content")
        expect(modal.get_by_role("heading", name="Adjust XP")).to_be_visible()
        modal.get_by_label("XP amount").fill("25")
        modal.get_by_role("button", name="Save").click()
        expect(modal).to_be_hidden()
        expect(page.get_by_text("XP: 300", exact=True)).to_be_visible()
        expect(name).to_have_value("Unsaved name")

    character.refresh_from_db()
    assert (character.name, character.xp) == (original_name, 300)


@pytest.mark.browser
@pytest.mark.parametrize("width", [390, 1280])
def test_sheet_adjustment_previews_and_allows_level_up(
    width, live_server, login, player, character
):
    from playwright.sync_api import expect

    Character.objects.filter(pk=character.pk).update(level=1, xp=275)
    session = login(player).cookies["sessionid"].value
    url = live_server.url + _url(character, "detail")
    with _chromium_page(width, live_server.url, session) as page:
        page.goto(url)
        page.get_by_role("link", name="Adjust XP").click()
        modal = page.locator("#app-modal .modal-dialog > .modal-content")
        expect(modal.get_by_role("heading", name="Adjust XP")).to_be_visible()

        modal.get_by_label("XP amount").fill("25")
        expect(modal.locator("#xp-preview")).to_contain_text("Unlocks level up to 2")
        modal.get_by_label("Subtract XP").check()
        expect(modal.locator("#xp-preview")).to_contain_text("New total: 250 XP")
        modal.get_by_label("Add XP").check()
        expect(modal.locator("#xp-preview")).to_contain_text("New total: 300 XP")
        modal.get_by_role("button", name="Save").click()
        level_up = page.get_by_role("button", name="Level up to 2")
        expect(level_up).to_be_visible()
        level_up.click()
        expect(page.get_by_role("heading", name="Level 2!")).to_be_visible()


@pytest.mark.story("U1133")
def test_staff_sees_adjust_and_required_note_and_history(login, game_master, player, character):
    from rewards.models import SelfXP

    Character.objects.filter(pk=character.pk).update(level=1, xp=0)
    for i in range(6):
        SelfXP.objects.create(character=character, amount=i + 1, added_by=player, note=f"n{i}")
    client = login(game_master)
    sheet = client.get(_url(character, "detail")).content
    assert b"Adjust XP" in sheet
    assert b'id="level-up"' not in sheet
    assert b"Adjust XP" in client.get(_url(character, "edit")).content
    body = client.get(_url(character, "xp_adjust"), **HTMX).content.decode()
    assert 'id="xp-note"' in body and " required" in body.split('id="xp-note"')[1][:200]
    assert body.count("<li>") == 5
    page = strip_tokens(body)
    assert "n5" in page and "n0" not in page


@pytest.mark.story("U1133")
def test_owner_note_is_optional_in_modal(login, player, character):
    Character.objects.filter(pk=character.pk).update(level=1, xp=0)
    body = login(player).get(_url(character, "xp_adjust"), **HTMX).content.decode()
    assert "Note (optional)" in body
    assert "No changes yet." in body
