"""Species portrait rules at the character edit page."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import sync_playwright

from character_options.models import Species

pytestmark = pytest.mark.django_db


def _edit(club, character):
    return reverse("characters:edit", args=[club.slug, character.pk])


def _visible_sets(response):
    html = BeautifulSoup(response.content, "html.parser")
    return [
        group["data-portrait-set"] for group in html.select("[data-portrait-set]:not([hidden])")
    ]


@pytest.mark.story("U815")
def test_edit_rejects_another_species_and_accepts_a_matching_alias(club, character, player, login):
    character.species = "Human"
    character.save(update_fields=["species"])
    client = login(player)
    url = _edit(club, character)
    page = client.get(url)
    assert _visible_sets(page) == ["human"]
    assert "No portrait" in page.content.decode()
    data = {"name": character.name, "species": "Human"}
    for key in ("dwarf_1", "dwarf_fighter"):
        response = client.post(url, {**data, "portrait": key})
        assert response.status_code == 200
        assert response.context["form"].errors["portrait"] == [
            "Pick a portrait for Human, or No portrait."
        ]
        character.refresh_from_db()
        assert character.portrait == ""
    assert client.post(url, {**data, "portrait": "human_cleric"}).status_code == 302
    character.refresh_from_db()
    assert character.portrait == "human_1"


@pytest.mark.story("U815")
def test_species_change_keeps_saved_portrait_until_replaced(club, character, player, login):
    character.species, character.portrait = "Dwarf", "dwarf_1"
    character.save(update_fields=["species", "portrait"])
    client = login(player)
    url = _edit(club, character)
    data = {"name": character.name, "species": "Human"}
    assert client.post(url, {**data, "portrait": "dwarf_1"}).status_code == 302
    character.refresh_from_db()
    assert (character.species, character.portrait) == ("Human", "dwarf_1")
    page = client.get(url)
    assert _visible_sets(page) == ["human"]
    assert "<div data-current-portrait>" in page.content.decode()
    assert 'value="dwarf_1" id="id_portrait_1_0" checked' in page.content.decode()

    assert client.post(url, {**data, "portrait": "human_2"}).status_code == 302
    assert client.post(url, {**data, "portrait": "dwarf_1"}).status_code == 200
    character.refresh_from_db()
    assert character.portrait == "human_2"


@pytest.mark.story("U815")
@pytest.mark.story("U816")
def test_custom_species_can_use_a_linked_set_or_the_initial(club, character, player, login):
    species = Species.objects.create(club=club, name="Wood Elf", portrait_set="elf")
    character.species = species.name
    character.save(update_fields=["species"])
    client = login(player)
    url = _edit(club, character)
    assert _visible_sets(client.get(url)) == ["elf"]
    data = {"name": character.name, "species": "Other", "species_freetext": "wood elf"}
    assert client.post(url, {**data, "portrait": "elf_5"}).status_code == 302
    character.refresh_from_db()
    assert character.portrait == "elf_5"

    assert client.post(url, {**data, "portrait": ""}).status_code == 302
    species.portrait_set = ""
    species.save(update_fields=["portrait_set"])
    page = client.get(url)
    assert _visible_sets(page) == []
    assert '<p class="form-text" data-no-portrait-set>' in page.content.decode()
    preview = page.content.decode().split("data-portrait-preview", 1)[1].split("</div>", 1)[0]
    assert "wm-portrait--initial" in preview
    assert client.post(url, {**data, "portrait": "elf_5"}).status_code == 200


@pytest.mark.browser
@pytest.mark.story("U815")
@pytest.mark.parametrize("width", [390, 1280])
def test_species_picker_keyboard_and_print(
    width, live_server, transactional_db, club, character, player, login
):
    Species.objects.create(club=club, name="Dwarf")
    Species.objects.create(club=club, name="Human")
    Species.objects.create(club=club, name="Wood Elf", portrait_set="elf")
    character.species, character.portrait = "Dwarf", "dwarf_1"
    character.save(update_fields=["species", "portrait"])
    session_id = login(player).cookies["sessionid"].value
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        context = browser.new_context(viewport={"width": width, "height": 850})
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        page.goto(live_server.url + _edit(club, character))
        picker = page.locator("[data-portrait-picker]")
        visible = picker.locator('input[name="portrait"]:visible')
        assert visible.evaluate_all("(radios) => radios.map(r => r.value)") == [
            "",
            *(f"dwarf_{number}" for number in range(1, 6)),
        ]
        species = page.locator("#id_species")
        species.select_option("Human")
        current = picker.locator("[data-current-portrait] input")
        assert current.is_visible() and current.is_checked()
        assert visible.evaluate_all("(radios) => radios.map(r => r.value)") == [
            "",
            "dwarf_1",
            *(f"human_{number}" for number in range(1, 6)),
        ]

        picker.locator('input[name="portrait_color"]').last.focus()
        page.keyboard.press("Tab")
        assert current.evaluate("(radio) => radio === document.activeElement")
        page.keyboard.press("ArrowRight")
        assert picker.locator('input[value="human_1"]').is_checked()

        species.select_option("Other")
        assert picker.locator("[data-no-portrait-set]").is_visible()
        assert picker.locator('input[name="portrait"][value=""]').is_checked()
        assert picker.locator("[data-portrait-preview] .wm-portrait--initial").is_visible()
        page.locator("#id_species_freetext").fill("wood elf")
        assert picker.locator('[data-portrait-set="elf"]').is_visible()
        assert not picker.locator("[data-no-portrait-set]").is_visible()
        picker.locator('input[value="elf_3"]').check()
        disc = picker.locator("[data-portrait-preview] .wm-portrait")
        assert disc.locator("use").get_attribute("href").endswith("/elf_3.svg#art")

        page.emulate_media(media="print")
        assert disc.evaluate("(el) => getComputedStyle(el).color") == "rgb(0, 0, 0)"
        assert disc.evaluate("(el) => getComputedStyle(el).backgroundColor") == "rgb(255, 255, 255)"
