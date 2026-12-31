"""Background ideas stay outside the player's writing."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from character_options.background_prompts import BACKGROUND_PROMPTS, GENERAL_PROMPTS
from character_options.models import Background
from character_options.services import seed_default_options
from player_characters.models import PERSONALITY_FIELDS
from tests.browser import open_page, session_cookie

pytestmark = pytest.mark.story("U2425")


def url(character, page):
    return reverse(f"characters:{page}", args=[character.club.slug, character.pk])


@pytest.mark.parametrize("page", ["edit", "setup_about"])
@pytest.mark.parametrize("name", ["Soldier", "Sage", "Traveler", "", "Blank"])
def test_field_prompts(login, player, character, page, name):
    seed_default_options(character.club)
    if name == "Blank":
        character.background_option = Background.objects.create(club=character.club, name=name)
    elif name in BACKGROUND_PROMPTS:
        character.background_option = Background.objects.get(club=character.club, name=name)
    character.background = name
    character.ideals = "Kindness"
    character.save()

    response = login(player).get(url(character, page))
    soup = BeautifulSoup(response.content, "html.parser")
    expected = BACKGROUND_PROMPTS.get(name, GENERAL_PROMPTS)
    for field in PERSONALITY_FIELDS:
        button = soup.select_one(f'button[aria-controls="prompts-{field}"]')
        panel = soup.select_one(f"#prompts-{field}")
        expanded = page == "setup_about" and field != "ideals"
        assert button["type"] == "button"
        assert button["aria-expanded"] == str(expanded).lower()
        assert ("show" in panel["class"]) == expanded
        assert [li.text for li in panel.select("li")] == list(expected[field])
        assert soup.select_one(f"#id_{field}").text.strip() == getattr(character, field)


def test_background_save_preserves_writing_and_omits_prompts_from_sheet(login, player, character):
    seed_default_options(character.club)
    client = login(player)
    path = url(character, "edit")
    writing = {field: f"My {field}" for field in PERSONALITY_FIELDS}
    for name in ("Soldier", "Sage"):
        data = {"name": character.name, "background": name, **writing}
        assert client.post(path, data).status_code == 302
        character.refresh_from_db()
        assert character.background_option.name == name
        sheet = client.get(url(character, "detail")).content.decode()
        for field, value in writing.items():
            assert getattr(character, field) == value
            assert BACKGROUND_PROMPTS[name][field][0] not in sheet


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
def test_change_background_by_phone(live_server, player, character):
    seed_default_options(character.club)
    Background.objects.create(club=character.club, name="Weaver", ideals_prompts="Why <silk>?")
    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, url(character, "edit"), width=375)
        select = page.locator("#id_background")
        button = page.locator('button[aria-controls="prompts-ideals"]')
        questions = page.locator("#prompts-ideals li")
        select.select_option("Soldier")
        for field in PERSONALITY_FIELDS:
            page.locator(f"#id_{field}").fill(f"My {field}")
        expect(button).to_have_attribute("aria-expanded", "false")
        button.press("Enter")
        expect(page.locator("#prompts-ideals.show")).to_be_visible()
        expect(questions.first).to_be_visible()
        expect(questions).to_have_text(list(BACKGROUND_PROMPTS["Soldier"]["ideals"]))
        for name, expected in [
            ("Sage", BACKGROUND_PROMPTS["Sage"]["ideals"]),
            ("Weaver", ["Why <silk>?"]),
            ("Other", GENERAL_PROMPTS["ideals"]),
        ]:
            select.select_option(name)
            expect(questions).to_have_text(list(expected))
            expect(button).to_have_attribute("aria-expanded", "true")
            if name == "Weaver":
                expect(page.locator("#prompts-bonds li")).to_have_text(GENERAL_PROMPTS["bonds"])
            for field in PERSONALITY_FIELDS:
                expect(page.locator(f"#id_{field}")).to_have_value(f"My {field}")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        button.press("Space")
        expect(questions.first).to_be_hidden()
        expect(button).to_have_attribute("aria-expanded", "false")

        page.goto(live_server.url + url(character, "setup_about"))
        expect(questions.first).to_be_visible()
        expect(button).to_have_attribute("aria-expanded", "true")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        button.press("Space")
        expect(questions.first).to_be_hidden()
        browser.close()
