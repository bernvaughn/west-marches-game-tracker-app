import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from character_options import movement
from character_options.models import Species
from player_characters.models import OTHER, Character

pytestmark = pytest.mark.story("U848")


@pytest.fixture
def edit_url(club, character):
    return reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})


def test_player_saves_small(club, character, login, player, edit_url):
    species = Species.objects.create(club=club, name="Human", sizes=["small", "medium"])
    character.species_option = species
    character.species = species.name
    character.save()
    client = login(player)

    page = client.get(edit_url)
    assert page.status_code == 200
    assert (
        BeautifulSoup(page.content, "html.parser")
        .select_one('select[name="size"] option[value="small"]')
        .text
        == "Small"
    )

    response = client.post(
        edit_url, {"name": character.name, "species": species.name, "size": "small"}
    )
    assert response.status_code == 302
    character.refresh_from_db()
    assert character.size == "small"
    assert movement.character_size(character)["text"] == "Small"

    page = client.get(edit_url)
    selected = BeautifulSoup(page.content, "html.parser").select_one(
        'select[name="size"] option[selected]'
    )
    assert selected["value"] == "small"


@pytest.mark.parametrize(
    ("sizes", "size", "text", "choices", "picked", "needs_pick"),
    [
        (None, "small", "", [], False, False),
        ([], "small", "", [], False, False),
        (["medium"], "small", "Medium", ["Medium"], False, False),
        (["medium", "small"], "small", "Small", ["Small", "Medium"], True, False),
        (["small", "medium"], "", "Small or Medium", ["Small", "Medium"], False, True),
        (["small", "medium"], "large", "Small or Medium", ["Small", "Medium"], False, True),
    ],
)
def test_character_size(sizes, size, text, choices, picked, needs_pick):
    species = Species(sizes=sizes) if sizes is not None else None
    character = Character(species_option=species, size=size)
    assert movement.character_size(character) == {
        "text": text,
        "choices": choices,
        "picked": picked,
        "needs_pick": needs_pick,
    }


def test_edit_refuses_unsupported_size(club, character, login, player, edit_url):
    species = Species.objects.create(club=club, name="Human", sizes=["small", "medium"])
    response = login(player).post(
        edit_url, {"name": character.name, "species": species.name, "size": "large"}
    )
    assert response.status_code == 200
    assert response.context["form"].errors["size"] == ["Pick a size your species allows."]
    character.refresh_from_db()
    assert character.size == ""


@pytest.mark.parametrize("sizes", [["medium"], [], None])
def test_edit_clears_pick_when_species_has_no_choice(
    sizes, club, character, login, player, edit_url
):
    character.size = "small"
    character.save()
    species = (
        Species.objects.create(club=club, name="Goliath", sizes=sizes)
        if sizes is not None
        else None
    )
    response = login(player).post(
        edit_url,
        {
            "name": character.name,
            "species": species.name if species else OTHER,
            "species_freetext": "Custom species",
            "size": "small",
        },
    )
    assert response.status_code == 302
    character.refresh_from_db()
    assert character.size == ""
    assert character.species_option == species
