import json

import pytest
from django.urls import reverse

from agent_access.mcp import tools_characters
from agent_access.mcp.server import AgentContext
from agent_access.tokens import create_token
from player_characters import setup
from player_characters.models import PERSONALITY_FIELDS

pytestmark = pytest.mark.story("U2411")

LABELS = {
    "personality_traits": "Personality traits",
    "ideals": "Ideals",
    "bonds": "Bonds",
    "flaws": "Flaws",
}
HIDDEN = ("sheet-personality", "Personality", "Add personality", "Only you and the GMs")


def url(character, page):
    return reverse(f"characters:{page}", args=[character.club.slug, character.pk])


def fill(character, **values):
    for name, text in values.items():
        setattr(character, name, text)
    character.save()


def test_all_empty(login, player, other_player, character):
    sheet = url(character, "detail")
    html = login(player).get(sheet).content.decode()
    assert "Add personality, ideals, bonds and flaws" in html
    assert 'id="sheet-personality"' not in html
    other = login(other_player).get(sheet).content.decode()
    for text in HIDDEN:
        assert text not in other
    assert next(s for s in setup.steps(character) if s.key == "about").optional
    assert login(player).get(url(character, "setup_about")).status_code == 200


def test_one_filled(login, player, game_master, character):
    fill(character, ideals="Freedom")
    html = login(player).get(url(character, "detail")).content.decode()
    assert 'id="sheet-ideals-heading"' in html
    assert "Freedom" in html
    assert "Only you and the GMs see this." in html
    assert "Add personality" not in html
    for name in ("personality_traits", "bonds", "flaws"):
        assert f"sheet-{name}-heading" not in html
    gm_html = login(game_master).get(url(character, "detail")).content.decode()
    assert "Freedom" in gm_html
    assert "Only you and the GMs see this." not in gm_html


def test_all_filled_long_text(login, player, character):
    client = login(player)
    text = "A long line.\n" * 100 + "x" * 600
    data = {"name": character.name, **{name: text.replace("\n", "\r\n") for name in LABELS}}
    assert client.post(url(character, "edit"), data).status_code == 302
    character.refresh_from_db()
    for name in LABELS:
        assert getattr(character, name) == text
    html = client.get(url(character, "detail")).content.decode()
    assert html.count("data-wm-show-more hidden") == 4
    for name, label in LABELS.items():
        assert f'aria-controls="sheet-{name}-text"' in html
        assert label in html
    data["bonds"] = "x" * 2001
    response = client.post(url(character, "edit"), data)
    assert "bonds" in response.context["form"].errors


@pytest.mark.parametrize("page", ["edit", "setup_about"])
@pytest.mark.parametrize("name", PERSONALITY_FIELDS)
def test_add_change_clear(login, player, character, page, name):
    client = login(player)
    form = url(character, page)
    assert f'name="{name}"' in client.get(form).content.decode()
    for text in ("Calm", "A <b> & **x**", ""):
        response = client.post(form, {"name": character.name, name: text})
        assert response.status_code == 302
        character.refresh_from_db()
        assert getattr(character, name) == text
        html = client.get(url(character, "detail")).content.decode()
        if text.startswith("A "):
            assert "A &lt;b&gt; &amp; **x**" in html
            assert "<b>" not in html


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_other_player_cannot_edit(login, other_player, character, page):
    fill(character, flaws="Proud")
    response = login(other_player).post(
        url(character, page), {"name": character.name, "flaws": "Hacked", "ideals": "Hacked"}
    )
    assert response.status_code == 403
    character.refresh_from_db()
    assert (character.flaws, character.ideals) == ("Proud", "")


def test_other_player_sees_nothing(login, other_player, character):
    fill(character, **{name: f"Secret {name}" for name in LABELS})
    html = login(other_player).get(url(character, "detail")).content.decode()
    assert "Secret" not in html
    for text in HIDDEN:
        assert text not in html


def test_connector(club, character, game_master, player, other_player):
    fill(character, **{name: f"Secret {name}" for name in LABELS})
    for user, seen in ((game_master, True), (player, True), (other_player, False)):
        conn, _ = create_token(user, club, "Agent")
        ctx = AgentContext(connection=conn, user=user, club=club)
        data = tools_characters.get_character(ctx, character_id=character.pk)
        for name in LABELS:
            assert (name in data) is seen
            if seen:
                assert data[name] == f"Secret {name}"
        assert ("Secret" in json.dumps(data)) is seen


@pytest.mark.browser
@pytest.mark.parametrize("width", [375, 1280])
def test_two_show_more_buttons(width, transactional_db, live_server, login, player, character):
    from playwright.sync_api import expect, sync_playwright

    fill(character, ideals="Line\n" * 20, bonds="Line\n" * 20)
    session = login(player).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": width, "height": 844})
            context.add_cookies([{"name": "sessionid", "value": session, "url": live_server.url}])
            page = context.new_page()
            page.goto(live_server.url + url(character, "detail"))
            buttons = page.get_by_role("button", name="Show more")
            expect(buttons).to_have_count(2)
            buttons.nth(1).focus()
            page.keyboard.press("Enter")
            expect(page.locator("#sheet-bonds-text")).not_to_have_class(
                "wm-sheet-about-text is-clamped"
            )
            expect(page.locator("#sheet-ideals-text")).to_have_class(
                "wm-sheet-about-text is-clamped"
            )
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        finally:
            browser.close()
