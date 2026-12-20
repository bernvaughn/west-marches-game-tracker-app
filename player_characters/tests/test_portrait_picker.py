"""The portrait picker on the character form."""

from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from player_characters import portraits
from player_characters.views.character_guided import GuidedCharacterForm

pytestmark = pytest.mark.django_db


def _edit(club, character):
    return reverse("characters:edit", args=[club.slug, character.pk])


def _post(client, club, character, **extra):
    data = {"name": character.name, **extra}
    return client.post(_edit(club, character), data)


@pytest.fixture
def dwarf(character):
    character.species = "Dwarf"
    character.char_class = "Fighter"
    character.save()
    return character


@pytest.mark.story("U814")
def test_edit_offers_five_dwarf_portraits(club, player, dwarf, login):
    response = login(player).get(_edit(club, dwarf))
    assert response.status_code == 200
    html = response.content.decode()
    for number in range(1, 6):
        assert f'name="portrait" value="dwarf_{number}"' in html


@pytest.mark.story("U607")
def test_matches_come_first(club, player, dwarf, login):
    html = login(player).get(_edit(club, dwarf)).content.decode()
    assert "Matches Dwarf" in html
    assert html.count('name="portrait"') == len(portraits.SILHOUETTES) + 1
    assert html.count('name="portrait_color"') == 8
    values = [v for v in html.split('name="portrait" value="')[1:] for v in [v.split('"', 1)[0]]]
    matches = ["", *(f"dwarf_{number}" for number in range(1, 6))]
    assert values == matches + [s.key for s in portraits.SILHOUETTES if s.key not in matches]


@pytest.mark.story("U607")
def test_no_match_lists_all(club, player, character, login):
    html = login(player).get(_edit(club, character)).content.decode()
    assert "All portraits" in html
    assert "Matches" not in html
    assert html.count('name="portrait"') == len(portraits.SILHOUETTES) + 1


@pytest.mark.story("U606")
def test_owner_picks_and_clears(club, player, character, login):
    client = login(player)
    assert (
        _post(client, club, character, portrait="elf_2", portrait_color="ocean").status_code == 302
    )
    character.refresh_from_db()
    assert (character.portrait, character.portrait_color) == ("elf_2", "ocean")
    _post(client, club, character, portrait="", portrait_color="ocean")
    character.refresh_from_db()
    assert character.portrait == ""
    sheet = client.get(reverse("characters:detail", args=[club.slug, character.pk]))
    assert "wm-portrait--initial" in sheet.content.decode()


@pytest.mark.story("U606")
def test_omitted_fields_keep_values(club, player, character, login):
    character.portrait, character.portrait_color = "elf_2", "ocean"
    character.save()
    _post(login(player), club, character)
    character.refresh_from_db()
    assert (character.portrait, character.portrait_color) == ("elf_2", "ocean")


@pytest.mark.story("U606")
def test_unknown_key_rejected(club, player, character, login):
    response = _post(login(player), club, character, portrait="nope")
    assert response.status_code == 200
    character.refresh_from_db()
    assert character.portrait == ""


@pytest.mark.story("U606")
def test_other_member_cannot_pick(club, other_player, character, login):
    client = login(other_player)
    assert client.get(_edit(club, character)).status_code == 403
    assert _post(client, club, character, portrait="elf_2").status_code == 403
    character.refresh_from_db()
    assert character.portrait == ""


@pytest.mark.story("U604")
@pytest.mark.story("U813")
def test_every_registry_key_has_an_svg():
    for entry in portraits.SILHOUETTES:
        assert finders.find(entry.static_path), entry.key
    folder = Path(finders.find(portraits.PORTRAIT_DIR))
    assert {p.stem for p in folder.glob("*.svg")} == {s.key for s in portraits.SILHOUETTES}


@pytest.mark.story("U606")
def test_guided_form_has_no_portrait():
    assert "portrait" not in GuidedCharacterForm.base_fields


@pytest.mark.story("U813")
def test_edit_selects_and_saves_canonical_key_for_alias(club, player, character, login):
    character.portrait = "dwarf_fighter"
    character.save(update_fields=["portrait"])
    client = login(player)
    response = client.get(_edit(club, character))
    assert response.status_code == 200
    assert response.context["form"]["portrait"].value() == "dwarf_1"

    assert _post(client, club, character, portrait="dwarf_fighter").status_code == 302
    character.refresh_from_db()
    assert character.portrait == "dwarf_1"
