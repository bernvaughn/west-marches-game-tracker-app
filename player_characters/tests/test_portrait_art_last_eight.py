import re
import xml.etree.ElementTree as ET

import pytest
from django.contrib.staticfiles import finders

from player_characters import portraits

SVG_NS = "{http://www.w3.org/2000/svg}"
LAST_EIGHT = (
    "halfling_rogue",
    "tiefling_sorcerer",
    "tiefling_warlock",
    "gnome_wizard",
    "goliath_fighter",
    "gnome_rogue",
    "dwarf_cleric",
    "human_wizard",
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


@pytest.mark.story("U604")
def test_keys_are_in_registry():
    keys = {s.key for s in portraits.SILHOUETTES}
    assert set(LAST_EIGHT) <= keys


@pytest.mark.story("U604")
@pytest.mark.parametrize("key", LAST_EIGHT)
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


@pytest.mark.story("U604")
@pytest.mark.parametrize("key", LAST_EIGHT)
def test_path_stays_in_the_frame(key):
    d = path_data(key)[1][0].get("d")
    assert re.fullmatch(r"[MLCQZ0-9.,\s-]+", d)
    assert d.count("Z") >= 2
    nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", d)]
    xs, ys = nums[0::2], nums[1::2]
    assert 0 <= min(xs) and max(xs) <= 120
    assert 0 <= min(ys) and max(ys) == 160


@pytest.mark.story("U604")
def test_the_eight_paths_differ():
    paths = {path_data(key)[1][0].get("d") for key in LAST_EIGHT}
    assert len(paths) == 8
