"""Tests for the trait pill tag and its places of use (U322)."""

import pytest
from django.template import Context, Template
from django.template.loader import render_to_string

from items.models import Item
from items.traits import default_color


def render(value, limit=None):
    extra = f" limit={limit}" if limit is not None else ""
    tpl = Template("{% load trait_tags %}{% trait_pills value" + extra + " %}")
    return tpl.render(Context({"value": value}))


def make_item(club, **kwargs):
    defaults = {"club": club, "name": "Thing", "value_cp": 0, "retired": False}
    defaults.update(kwargs)
    return Item.objects.create(**defaults)


@pytest.mark.story("U322")
def test_one_pill_per_trait_in_order():
    html = render("Light, Finesse")
    for name in ("Light", "Finesse"):
        assert f'<li class="wm-trait wm-trait--{default_color(name)}">{name}</li>' in html
    assert html.index("Light") < html.index("Finesse")


@pytest.mark.story("U322")
def test_printed_list_has_no_brackets():
    html = render("['Weapon', 'Handaxe']")
    assert html.count('class="wm-trait ') == 2
    assert "[" not in html and "'" not in html


@pytest.mark.story("U322")
def test_merged_enchanted_text_has_no_duplicates():
    html = render("Light, Finesse\n\nMagical, light")
    assert html.count('class="wm-trait ') == 3


@pytest.mark.story("U322")
def test_trait_text_is_escaped():
    html = render("<script>x</script>")
    assert "&lt;script&gt;" in html
    assert "<script>" not in html


@pytest.mark.story("U322")
def test_limit_adds_more_text():
    html = render("a, b, c, d", limit=2)
    assert html.count('class="wm-trait ') == 2
    assert "+2 more" in html
    assert "more" not in render("a, b", limit=2)


@pytest.mark.story("U322")
@pytest.mark.parametrize("value", ["", None, " , "])
def test_blank_renders_nothing(value):
    assert "<ul" not in render(value)


@pytest.mark.story("U322")
@pytest.mark.django_db
def test_details_body_shows_pills(club):
    item = make_item(club, traits="Light, Finesse\n\nMagical, light")
    html = render_to_string("items/_details_body.html", {"item": item, "loot_rows": []})
    assert html.count('class="wm-trait ') == 3


@pytest.mark.story("U322")
@pytest.mark.django_db
def test_item_card_shows_pills(club):
    item = make_item(club, traits="Light, Finesse")
    html = render_to_string(
        "player_characters/characters/_item_card.html",
        {"card": type("Card", (), {"item": item, "qty": 1, "use_circles": []})},
    )
    assert html.count('class="wm-trait ') == 2
