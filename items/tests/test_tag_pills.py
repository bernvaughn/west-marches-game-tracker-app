"""Item tags as colored pills (U361)."""

import re
from pathlib import Path

import pytest
from django.template import Context, Template

from accounts.models import Club
from items.models import Item
from items.tests.factories import ItemTagFactory
from items.traits import PALETTE_KEYS, default_color

pytestmark = [pytest.mark.django_db, pytest.mark.story("U361")]


def render(tags, extra=""):
    tpl = Template("{% load trait_tags %}{% tag_pills tags " + extra + " %}")
    return tpl.render(Context({"tags": tags}))


def other_club():
    return Club.objects.create(name="Other", slug="other")


def test_default_is_stable_and_ignores_case(club):
    a = ItemTagFactory.create(club, "Weapon")
    assert a.pill_color == default_color("weapon") == default_color("WEAPON")


def test_chosen_color_wins_and_blank_resets(club):
    tag = ItemTagFactory.create(club, "Weapon")
    default = tag.pill_color
    chosen = next(k for k in PALETTE_KEYS if k != default)
    tag.color = chosen
    tag.save()
    assert f"wm-trait--{chosen}" in render([tag])
    tag.color = ""
    tag.save()
    assert f"wm-trait--{default}" in render([tag])


def test_color_is_per_club(club):
    tag_a = ItemTagFactory.create(club, "Weapon")
    tag_b = ItemTagFactory.create(other_club(), "Weapon")
    chosen = next(k for k in PALETTE_KEYS if k != tag_a.pill_color)
    tag_a.color = chosen
    tag_a.save()
    tag_b.refresh_from_db()
    assert tag_b.color == ""
    item_b = Item.objects.create(club=tag_b.club, name="Blade", value_cp=1)
    item_b.tags.add(tag_b)
    html = render(item_b.tags.all())
    assert f"wm-trait--{default_color('Weapon')}" in html
    assert f"wm-trait--{chosen}" not in html or chosen == default_color("Weapon")


def test_dict_rows_new_and_escape():
    html = render([{"name": "<b>x</b>", "new": True}])
    assert "&lt;b&gt;x&lt;/b&gt; (new)" in html
    assert "<b>" not in html
    assert f"wm-trait--{default_color('<b>x</b>')}" in html
    assert 'aria-label="Tags"' in html


def test_limit_and_empty(club):
    tags = [ItemTagFactory.create(club, n) for n in ("a", "b", "c")]
    assert "+2 more" in render(tags, "limit=1")
    assert render([]).strip() == ""


def _lum(hex_color):
    rgb = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def test_palette_contrast():
    css = (Path(__file__).resolve().parents[2] / "static/css/components.css").read_text()
    for key in PALETTE_KEYS:
        m = re.search(
            r"\.wm-trait--" + key + r"\s*\{\s*background:\s*(#\w{6});\s*color:\s*(#\w{6});", css
        )
        assert m, key
        hi, lo = sorted((_lum(m.group(1)), _lum(m.group(2))), reverse=True)
        assert (hi + 0.05) / (lo + 0.05) >= 4.5, key
