import re
import xml.etree.ElementTree as ET

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from player_characters import portraits

SVG_NS = "{http://www.w3.org/2000/svg}"
FIRST_NEW_NUMBER = {"half_elf": 1, "half_orc": 1, "human": 4, "orc": 2, "tiefling": 3}
NEW_KEYS = tuple(
    f"{species}_{number}"
    for species, first in FIRST_NEW_NUMBER.items()
    for number in range(first, 6)
)
BANNED = ("stroke", "style=", "class=", "transform", "<text")


def read(key):
    path = finders.find(portraits.silhouette(key).static_path)
    assert path, f"no file for {key}"
    with open(path, encoding="utf-8") as f:
        return f.read()


def path_data(key):
    root = ET.fromstring(read(key))
    return root, list(root)


@pytest.mark.story("U814")
def test_keys_are_in_registry():
    keys = {s.key for s in portraits.SILHOUETTES}
    assert set(NEW_KEYS) <= keys


@pytest.mark.story("U814")
@pytest.mark.parametrize("key", NEW_KEYS)
def test_file_is_a_single_path_svg(key):
    text = read(key)
    assert len(text.encode()) < 6000
    assert 'xmlns="http://www.w3.org/2000/svg"' in text
    for word in BANNED:
        assert word not in text
    root, children = path_data(key)
    assert root.tag == f"{SVG_NS}svg"
    assert root.get("viewBox") == "0 0 120 160"
    assert len(children) == 1
    art = children[0]
    assert art.tag == f"{SVG_NS}path"
    assert len(list(art)) == 0
    assert art.attrib.keys() == {"id", "fill", "fill-rule", "d"}
    assert art.get("id") == "art"
    assert art.get("fill") == "currentColor"
    assert art.get("fill-rule") == "evenodd"


@pytest.mark.story("U814")
@pytest.mark.parametrize("key", NEW_KEYS)
def test_path_stays_in_the_frame(key):
    d = path_data(key)[1][0].get("d")
    assert re.fullmatch(r"[MLCQZ0-9.,\s-]+", d)
    assert d.count("Z") >= 2
    nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", d)]
    xs, ys = nums[0::2], nums[1::2]
    assert 0 <= min(xs) and max(xs) <= 120
    assert 0 <= min(ys) and max(ys) == 160


@pytest.mark.story("U814")
def test_new_paths_differ():
    paths = {path_data(key)[1][0].get("d") for key in NEW_KEYS}
    assert len(paths) == len(NEW_KEYS)


@pytest.mark.story("U814")
def test_all_eleven_species_have_five_portrait_files():
    srd = ("dragonborn", "dwarf", "elf", "gnome", "goliath", "half_elf")
    srd += ("half_orc", "halfling", "human", "orc", "tiefling")
    assert set(srd) <= {key for key, _ in portraits.SPECIES_SETS}
    for species in srd:
        entries = portraits.in_set(species)
        assert [entry.key for entry in entries] == [f"{species}_{number}" for number in range(1, 6)]
        for entry in entries:
            assert finders.find(entry.static_path), entry.key


@pytest.mark.story("U814")
@pytest.mark.parametrize("hybrid,parent", [("half_elf", "elf"), ("half_orc", "orc")])
def test_half_species_have_their_own_art(hybrid, parent):
    parent_paths = {path_data(entry.key)[1][0].get("d") for entry in portraits.in_set(parent)}
    for entry in portraits.in_set(hybrid):
        assert path_data(entry.key)[1][0].get("d") not in parent_paths


@pytest.mark.story("U814")
@pytest.mark.django_db
@pytest.mark.parametrize("species", FIRST_NEW_NUMBER)
def test_character_edit_offers_all_five_portraits(club, character, player, login, species):
    character.species = dict(portraits.SPECIES_SETS)[species]
    character.save(update_fields=["species"])
    url = reverse("characters:edit", args=[club.slug, character.pk])

    response = login(player).get(url)

    assert response.status_code == 200
    html = response.content.decode()
    for number in range(1, 6):
        assert f'name="portrait" value="{species}_{number}"' in html
