import re

import pytest
from django.template.loader import render_to_string

pytestmark = pytest.mark.story("U510")

EMPTY = ["Unvisited tile", "Safe town", "Unexplored", "Hidden location", "Credit badge"]
OWN_FILL = ["Visited tile", "Known location", "Forest"]


def _legend():
    terrains = [{"key": "forest", "label": "Forest"}]
    html = render_to_string("map/_legend.html", {"terrains": terrains, "svg_id": "t"})
    items = {}
    for chunk in html.split("<li>")[1:]:
        label = re.search(r"<span>(.*?)</span>", chunk).group(1)
        items[label] = re.search(r'<polygon class="([^"]*)"', chunk).group(1).split()
    return items


@pytest.mark.parametrize("label", EMPTY)
def test_empty_hexes_have_hex_empty(label):
    items = _legend()
    key = next(k for k in items if k.startswith(label))
    assert "hex-empty" in items[key]


@pytest.mark.parametrize("label", OWN_FILL)
def test_filled_swatches_keep_own_fill(label):
    items = _legend()
    key = next(k for k in items if k.startswith(label))
    assert "hex-empty" not in items[key]
