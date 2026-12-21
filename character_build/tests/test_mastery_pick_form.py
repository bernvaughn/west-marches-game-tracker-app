"""Weapon mastery choices on the player page and in build previews."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from character_build import preview
from character_build.build import load_build
from character_build.choices import record_pick
from character_build.forms_preview import choice_selects
from character_build.models import CharacterChoice
from character_build.tests.test_mastery_choice import mastery as mastery
from character_build.tests.test_mastery_choice import weapon

pytestmark = pytest.mark.django_db


@pytest.fixture
def weapons(club):
    return (
        weapon(club, "Mace", "simple_melee"),
        weapon(club, "Dart", "simple_ranged", mastery="vex"),
        weapon(club, "Longsword"),
        weapon(club, "Longbow", "martial_ranged", mastery="slow"),
    )


@pytest.fixture
def choices_url(club, character):
    return reverse("character_build:choices", args=[club.slug, character.pk])


@pytest.mark.story("U854")
def test_mastery_select_groups_weapons_and_saves_pick(
    character, mastery, weapons, choices_url, login, player
):
    client = login(player)
    response = client.get(choices_url)
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    card = page.select_one(f"#slot-{mastery.pk}-0")
    field = f"pick-{mastery.pk}-0-value"
    (select,) = card.select("select")
    assert select["name"] == field
    assert card.select_one(f'label[for="{select["id"]}"]').get_text(strip=True) == "Weapon"
    placeholder = select.find("option", recursive=False)
    assert (placeholder["value"], placeholder.text) == ("", "Choose a weapon")
    assert [
        (group["label"], [option.text for option in group.select("option")])
        for group in select.select("optgroup")
    ] == [
        ("Simple weapons", ["Mace (Sap)", "Dart (Vex)"]),
        ("Martial weapons", ["Longsword (Sap)", "Longbow (Slow)"]),
    ]

    longsword = weapons[2]
    assert client.post(choices_url, {field: longsword.pk}).status_code == 302
    assert (
        CharacterChoice.objects.get(character=character, feature=mastery, slot=0).weapon
        == longsword
    )


@pytest.mark.story("U854")
def test_duplicate_mastery_post_shows_error_on_card(
    character, mastery, weapons, choices_url, login, player
):
    longsword = weapons[2]
    record_pick(character, mastery, 0, longsword, "", None)
    response = login(player).post(choices_url, {f"pick-{mastery.pk}-1-value": longsword.pk})
    assert response.status_code == 400
    page = BeautifulSoup(response.content, "html.parser")
    error = page.select_one(f"#slot-{mastery.pk}-1-errors")
    assert "Longsword is already a weapon mastery pick." in error.get_text()
    assert CharacterChoice.objects.filter(character=character, feature=mastery).count() == 1


@pytest.mark.story("U854")
def test_level_based_count_on_open_and_made_choices(
    character, mastery, weapons, choices_url, login, player
):
    record_pick(character, mastery, 0, weapons[2], "", None)
    response = login(player).get(choices_url)
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    assert "(choice 4 of 4)" in page.select_one(f"#slot-{mastery.pk}-3 legend").get_text()
    made = page.select_one("#choices-made").find_next_sibling("ul")
    assert "(choice 1 of 4)" in made.get_text()


@pytest.mark.story("U854")
@pytest.mark.parametrize("scope", [preview.Scope.STAFF, preview.Scope.PLAYER])
def test_preview_keeps_mastery_pick(club, character, mastery, weapons, scope):
    character.ability_method = "roll"
    character.save(update_fields=["ability_method"])
    longsword = weapons[2]
    record_pick(character, mastery, 0, longsword, "", None)
    inp = preview.from_character(character)
    assert inp.choices[0].value == str(longsword.pk)

    draft, state, warnings = preview.preview_state(club, inp, scope=scope)
    assert warnings == []
    assert state.slots[0].pick.weapon == longsword
    first = choice_selects(draft, state)[0]
    assert first["label"] == "Weapon Mastery (1)"
    assert first["selected"] == f"{mastery.pk}:0:{longsword.pk}"
    assert dict(first["options"])[first["selected"]] == "Longsword (Sap)"
    assert choice_selects(character, load_build(character))[0] == first
