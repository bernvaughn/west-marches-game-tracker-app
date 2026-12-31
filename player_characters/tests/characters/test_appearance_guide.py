import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from character_options.models import Species
from tests.browser import open_page, session_cookie

pytestmark = pytest.mark.story("U2422")

GUIDE = "Dwarves are usually 4 ft to 5 ft tall and 130 to 170 lb."
NOTE = "That is outside the usual range for a Dwarf."


def url(character, page):
    return reverse(f"characters:{page}", args=[character.club.slug, character.pk])


@pytest.fixture
def dwarf(character):
    return Species.objects.create(
        club=character.club,
        name="Dwarf",
        usual_height_min_in=48,
        usual_height_max_in=60,
        usual_weight_min_lb=130,
        usual_weight_max_lb=170,
    )


@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_outside_measurements_save_with_note(login, player, character, dwarf, page):
    character.species_option = dwarf
    character.species = dwarf.name
    character.save()
    client = login(player)
    path = url(character, page)
    html = client.get(path).content.decode()
    assert f'<div id="appearance-range">{GUIDE}</div>' in html
    data = {"name": character.name, "species": "Dwarf", "height_feet": 6, "weight_lb": 170}
    assert client.post(path, data).status_code == 302
    character.refresh_from_db()
    assert (character.height_in, character.weight_lb) == (72, 170)
    html = client.get(path).content.decode()
    assert NOTE in BeautifulSoup(html, "html.parser").select_one("#appearance-note").text
    assert html.index('name="weight_lb"') < html.index(GUIDE) < html.index(NOTE)
    assert html.index(NOTE) < html.index('name="physical_description"')


@pytest.mark.parametrize("name", ["", "Traveler", "Elf"])
@pytest.mark.parametrize("page", ["edit", "setup_about"])
def test_no_guide_without_a_range(login, player, character, name, page):
    character.species = name
    if name == "Elf":
        character.species_option = Species.objects.create(club=character.club, name=name)
    character.save()
    html = login(player).get(url(character, page)).content.decode()
    assert '<div id="appearance-range"></div>' in html
    assert '<div id="appearance-note"></div>' in html


def test_invalid_edit_keeps_posted_species_and_height_only_guide(login, player, character, dwarf):
    dwarf.usual_weight_min_lb = None
    dwarf.save()
    response = login(player).post(url(character, "edit"), {"species": "Dwarf", "weight_lb": 300})
    assert response.status_code == 200
    html = response.content.decode()
    guide = BeautifulSoup(html, "html.parser").select_one("#appearance-guide")
    assert guide.get_text(strip=True) == "Dwarves are usually 4 ft to 5 ft tall."


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
def test_live_species_guide_keeps_measurements(live_server, player, character, dwarf):
    Species.objects.create(
        club=character.club, name="Kenku", usual_weight_min_lb=80, usual_weight_max_lb=120
    )
    session = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = open_page(pw, live_server, session, url(character, "edit"), width=375)
        species = page.locator("#id_species")
        guide = page.locator("#appearance-guide")
        feet = page.locator("#id_height_feet")
        inches = page.locator("#id_height_inches")
        weight = page.locator("#id_weight_lb")
        species.select_option("Dwarf")
        expect(guide).to_have_text(GUIDE)
        feet.fill("5")
        inches.fill("1")
        expect(guide).to_contain_text(NOTE)
        inches.fill("0")
        weight.fill("130")
        expect(guide).to_have_text(GUIDE)
        weight.fill("120")
        expect(guide).to_contain_text(NOTE)
        species.select_option("Kenku")
        expect(guide).to_have_text("A Kenku usually weighs 80 to 120 lb.")
        assert guide.bounding_box()["x"] + guide.bounding_box()["width"] <= 375
        species.select_option("Other")
        expect(guide).to_have_text("")
        expect(feet).to_have_value("5")
        expect(inches).to_have_value("0")
        expect(weight).to_have_value("120")
        browser.close()
