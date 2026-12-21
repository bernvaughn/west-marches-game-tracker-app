import re
import xml.etree.ElementTree as ET

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse

from player_characters import portraits

SVG_NS = "{http://www.w3.org/2000/svg}"
BANNED = ("stroke", "style=", "class=", "transform", "<text")
KEYS = tuple(s.key for s in portraits.SILHOUETTES)
SPECIES = tuple(key for key, _ in portraits.SPECIES_SETS)
SRD_SPECIES = (
    "dragonborn",
    "dwarf",
    "elf",
    "gnome",
    "goliath",
    "half_elf",
    "half_orc",
    "halfling",
    "human",
    "orc",
    "tiefling",
)
MORE_SPECIES = (
    "aasimar",
    "changeling",
    "kalashtar",
    "khoravar",
    "firbolg",
    "genasi",
    "shifter",
    "warforged",
    "aarakocra",
    "kenku",
    "tabaxi",
    "tortle",
)


def read(key):
    path = finders.find(portraits.silhouette(key).static_path)
    assert path, f"no file for {key}"
    with open(path, encoding="utf-8") as f:
        return f.read()


def path_data(key):
    root = ET.fromstring(read(key))
    return root, list(root)


def path_d(key):
    return path_data(key)[1][0].get("d")


@pytest.mark.story("U604", "U814", "U833")
def test_registry_has_every_species_set():
    assert set(SRD_SPECIES) | set(MORE_SPECIES) <= set(SPECIES)
    expected = {
        f"{species}_{number}" for species in SRD_SPECIES + MORE_SPECIES for number in range(1, 6)
    }
    assert expected <= set(KEYS)


@pytest.mark.story("U604", "U814", "U833")
@pytest.mark.parametrize("key", KEYS)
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


@pytest.mark.story("U604", "U814", "U833")
@pytest.mark.parametrize("key", KEYS)
def test_path_stays_in_the_frame(key):
    d = path_d(key)
    assert re.fullmatch(r"[MLCQZ0-9.,\s-]+", d)
    assert d.count("Z") >= 2
    nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", d)]
    xs, ys = nums[0::2], nums[1::2]
    assert 0 <= min(xs) and max(xs) <= 120
    assert 0 <= min(ys) and max(ys) == 160


@pytest.mark.story("U604", "U814", "U833")
def test_every_portrait_has_its_own_path():
    owner = {}
    for key in KEYS:
        d = path_d(key)
        assert d not in owner, f"{key} copies {owner.get(d)}"
        owner[d] = key


@pytest.mark.story("U814", "U833")
@pytest.mark.parametrize("species", SPECIES)
def test_species_has_five_rows_and_files(species):
    entries = portraits.in_set(species)
    assert [entry.key for entry in entries] == [f"{species}_{number}" for number in range(1, 6)]
    for entry in entries:
        assert finders.find(entry.static_path), entry.key


@pytest.mark.story("U814", "U833")
@pytest.mark.django_db
@pytest.mark.parametrize("species", SPECIES)
def test_character_edit_offers_all_five_portraits(club, character, player, login, species):
    character.species = dict(portraits.SPECIES_SETS)[species]
    character.save(update_fields=["species"])
    url = reverse("characters:edit", args=[club.slug, character.pk])

    response = login(player).get(url)

    assert response.status_code == 200
    html = response.content.decode()
    for number in range(1, 6):
        assert f'name="portrait" value="{species}_{number}"' in html
