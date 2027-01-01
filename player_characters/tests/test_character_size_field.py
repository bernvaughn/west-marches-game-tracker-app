import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from character_options.models import Species
from tests.browser import open_page, session_cookie

pytestmark = pytest.mark.story("U2479")


@pytest.fixture
def edit_url(club, character):
    return reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})


def give(character, sizes, name="Kin"):
    species = Species.objects.create(club=character.club, name=name, sizes=sizes)
    character.species_option = species
    character.species = name
    character.save()
    return species


def page(client, url):
    return BeautifulSoup(client.get(url).content, "html.parser")


def test_one_size_shows_text(character, login, player, edit_url):
    give(character, ["medium"])
    soup = page(login(player), edit_url)
    assert soup.select_one("[data-size-field]").get("hidden") is None
    assert soup.select_one("[data-size-choice]").has_attr("hidden")
    assert soup.select_one("[data-size-label]").text == "Medium"


def test_two_sizes_list_only_those(character, login, player, edit_url):
    give(character, ["small", "medium"])
    soup = page(login(player), edit_url)
    assert soup.select_one("[data-size-choice]").get("hidden") is None
    values = [o["value"] for o in soup.select('select[name="size"] option')]
    assert values == ["", "small", "medium"]


def test_no_sizes_hides_field(character, login, player, edit_url):
    give(character, [])
    assert page(login(player), edit_url).select_one("[data-size-field]").has_attr("hidden")


def test_custom_species_hides_field(character, login, player, edit_url):
    character.species = "Homebrew"
    character.save()
    assert page(login(player), edit_url).select_one("[data-size-field]").has_attr("hidden")


def test_bad_size_still_errors_after_species_change(character, login, player, edit_url):
    give(character, ["small", "medium"])
    response = login(player).post(
        edit_url, {"name": character.name, "species": "Kin", "size": "large"}
    )
    assert response.status_code == 200
    assert response.context["form"].errors["size"] == ["Pick a size your species allows."]


@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
def test_live_species_change_updates_size(live_server, player, character):
    club = character.club
    Species.objects.create(club=club, name="Elf", sizes=["medium"])
    Species.objects.create(club=club, name="Human", sizes=["small", "medium"])
    session = session_cookie(player)
    path = reverse("characters:edit", args=[club.slug, character.pk])
    with sync_playwright() as pw:
        browser, pg = open_page(pw, live_server, session, path, width=375)
        species = pg.locator("#id_species")
        size = pg.locator("#id_size")
        label = pg.locator("[data-size-label]")
        species.select_option("Elf")
        expect(label).to_have_text("Medium")
        expect(size).to_be_hidden()
        species.select_option("Human")
        expect(size).to_be_visible()
        expect(size).to_have_value("")
        assert size.locator("option").all_inner_texts() == ["Pick a size", "Small", "Medium"]
        size.select_option("small")
        species.select_option("Elf")
        expect(label).to_have_text("Medium")
        species.select_option("Human")
        expect(size).to_have_value("")
        species.select_option("Other")
        expect(pg.locator("[data-size-field]")).to_be_hidden()
        assert pg.evaluate("document.documentElement.scrollWidth") <= 375
        browser.close()
