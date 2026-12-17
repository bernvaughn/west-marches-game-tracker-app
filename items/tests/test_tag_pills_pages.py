"""Item tags show as colored pills on item pages, cards and previews (U361)."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from agent_access.previews import preview_for
from agent_access.tests.test_a73_item_tag_proposals import propose_kind
from items.models import Item
from items.tests.factories import make_item_tag
from items.traits import default_color
from player_characters.item_cards import build_cards
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U361")]


def other_color(name):
    return "purple" if default_color(name) != "purple" else "teal"


@pytest.fixture
def tagged(club):
    item = Item.objects.create(club=club, name="Thing", value_cp=10)
    zeta = make_item_tag(club, "zeta")
    zeta.color = "purple"
    zeta.save()
    item.tags.add(zeta, make_item_tag(club, "alpha"))
    return item


def assert_pills(html, item):
    assert html.index("alpha") < html.index("zeta")
    assert f"wm-trait--{default_color('alpha')}" in html
    assert "wm-trait--purple" in html


def test_details_body(tagged):
    html = render_to_string("items/_details_body.html", {"item": tagged, "loot_rows": []})
    assert_pills(html, tagged)
    assert 'aria-label="Tags"' in html
    assert "wm-badge" not in html.split("Tags")[1].split("</dd>")[0]


def test_details_modal_and_page(login, club, player, tagged):
    c = login(player)
    for name in ("items:details_modal", "items:detail"):
        html = strip_tokens(c.get(reverse(name, args=[club.slug, tagged.pk])))
        assert_pills(html, tagged)


def test_item_card(tagged):
    card = build_cards([(tagged, 1)])[0]
    html = render_to_string("player_characters/characters/_item_card.html", {"card": card})
    assert "wm-item-card-tags" in html
    assert_pills(html, tagged)


def test_catalogue(login, club, player, tagged):
    html = strip_tokens(login(player).get(reverse("items:index", args=[club.slug])))
    assert_pills(html, tagged)
    assert '<div class="no-print">' in html


def test_color_scoped_to_club(login, club, other_club, player, tagged):
    weapon = make_item_tag(club, "Weapon")
    weapon.color = other_color("Weapon")
    weapon.save()
    other_tag = make_item_tag(other_club, "Weapon")
    item = Item.objects.create(club=other_club, name="Axe", value_cp=1)
    item.tags.add(other_tag)
    html = render_to_string("items/_details_body.html", {"item": item, "loot_rows": []})
    assert f"wm-trait--{default_color('Weapon')}" in html
    assert f"wm-trait--{other_color('Weapon')}" not in html or other_color(
        "Weapon"
    ) == default_color("Weapon")


def test_proposal_preview_pills(club, gm_connection):
    blade = make_item_tag(club, "blade")
    blade.color = other_color("blade")
    blade.save()
    change = propose_kind(
        club, gm_connection[0], "item_create", {"name": "Sword", "tags": ["blade", "sharp"]}
    )
    _, ctx = preview_for(change)
    assert ctx["proposed_tags"][0]["color"] == blade.pill_color
    html = render_to_string("items/_details_body.html", ctx)
    assert f"wm-trait--{blade.pill_color}" in html
    assert "sharp (new)" in html
    assert f"wm-trait--{default_color('sharp')}" in html
