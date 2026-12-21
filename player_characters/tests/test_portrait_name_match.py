"""A species gets its portrait set by name, and twelve more sets exist."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from playwright.sync_api import sync_playwright

from character_options.defaults import DEFAULT_CLASSES
from character_options.models import Species
from player_characters import portraits

pytestmark = pytest.mark.django_db

NEW_SETS = [
    "aasimar",
    "warforged",
    "aarakocra",
    "genasi",
    "tabaxi",
    "kenku",
    "tortle",
    "firbolg",
    "changeling",
    "kalashtar",
    "khoravar",
    "shifter",
]


def _edit(club, character):
    return reverse("characters:edit", args=[club.slug, character.pk])


def _visible_sets(response):
    html = BeautifulSoup(response.content, "html.parser")
    return [g["data-portrait-set"] for g in html.select("[data-portrait-set]:not([hidden])")]


@pytest.mark.story("U834")
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Changeling 2024", "changeling"),
        ("changeling", "changeling"),
        (" CHANGELING ", "changeling"),
        ("Changeling (SRD)", "changeling"),
        ("Kalashtar 2024", "kalashtar"),
        ("Khoravar 2024", "khoravar"),
        ("Shifter 2024", "shifter"),
        ("Half Elf", "half_elf"),
        ("Wood Elf", None),
        ("Owlin", None),
        ("", None),
        (None, None),
    ],
)
def test_set_key_for_name(name, expected):
    assert portraits.set_key_for_name(name) == expected


@pytest.mark.story("U834")
def test_club_link_overrides_the_name_match(club):
    assert Species(club=club, name="Changeling 2024").portrait_set_key == "changeling"
    assert Species(club=club, name="Changeling 2024", portrait_set="elf").portrait_set_key == "elf"


@pytest.mark.story("U834")
def test_edit_page_uses_the_name_match_and_the_club_link(club, character, player, login):
    species = Species.objects.create(club=club, name="Changeling 2024")
    character.species = species.name
    character.save(update_fields=["species"])
    client = login(player)
    url = _edit(club, character)
    assert _visible_sets(client.get(url)) == ["changeling"]
    data = {"name": character.name, "species": species.name}
    assert client.post(url, {**data, "portrait": "tabaxi_1"}).status_code == 200
    assert client.post(url, {**data, "portrait": "changeling_3"}).status_code == 302
    character.refresh_from_db()
    assert character.portrait == "changeling_3"
    species.portrait_set = "elf"
    species.save(update_fields=["portrait_set"])
    assert _visible_sets(client.get(url)) == ["elf"]


@pytest.mark.story("U833")
def test_twelve_new_species_have_five_portraits_each():
    by_species = {}
    for sil in portraits.SILHOUETTES:
        by_species.setdefault(sil.key.rsplit("_", 1)[0], []).append(sil.key)
    for key in NEW_SETS:
        assert by_species[key] == [f"{key}_{n}" for n in range(1, 6)]
    from django.contrib.staticfiles import finders

    for sil in portraits.SILHOUETTES:
        assert finders.find(sil.static_path), sil.key


@pytest.mark.story("U833")
def test_no_portrait_key_has_a_class_name():
    names = {name.casefold().replace(" ", "_") for name in DEFAULT_CLASSES}
    for sil in portraits.SILHOUETTES:
        assert not any(name in sil.key for name in names), sil.key


@pytest.mark.browser
@pytest.mark.story("U834")
@pytest.mark.parametrize("width", [390, 1280])
def test_new_species_picker_keyboard_and_print(
    width, live_server, transactional_db, club, character, player, login
):
    Species.objects.create(club=club, name="Tabaxi 2024")
    character.species = "Tabaxi 2024"
    character.save(update_fields=["species"])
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
            *(f"tabaxi_{n}" for n in range(1, 6)),
        ]
        visible.first.focus()
        page.keyboard.press("ArrowRight")
        assert picker.locator('input[value="tabaxi_1"]').is_checked()
        page.keyboard.press("ArrowRight")
        assert picker.locator('input[value="tabaxi_2"]').is_checked()
        disc = picker.locator("[data-portrait-preview] .wm-portrait")
        page.emulate_media(media="print")
        assert disc.evaluate("(el) => getComputedStyle(el).color") == "rgb(0, 0, 0)"
        assert disc.evaluate("(el) => getComputedStyle(el).backgroundColor") == "rgb(255, 255, 255)"
