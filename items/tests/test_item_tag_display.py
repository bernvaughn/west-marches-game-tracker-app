"""Item pages, cards and pickers show tags, not traits (U323)."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from items.models import Item
from items.tests.factories import ItemTagFactory
from player_characters.item_cards import build_cards

pytestmark = [pytest.mark.django_db, pytest.mark.story("U323")]


@pytest.fixture
def tagged(club):
    item = Item.objects.create(club=club, name="Thing", value_cp=10)
    item.tags.add(ItemTagFactory.create(club, "zeta"), ItemTagFactory.create(club, "Alpha"))
    return item


def card_html(item):
    card = build_cards([(item, 1)])[0]
    return render_to_string("player_characters/characters/_item_card.html", {"card": card})


def test_details_body(tagged):
    html = render_to_string("items/_details_body.html", {"item": tagged, "loot_rows": []})
    assert "OldTrait" not in html and "Traits" not in html
    assert "Alpha" in html and "zeta" in html


def test_item_card(tagged):
    html = card_html(tagged)
    assert "Tags" in html and "OldTrait" not in html
    assert html.index("Alpha") < html.index("zeta")
    assert html.count("wm-trait ") == 2


def test_catalogue(login, club, player, tagged):
    html = login(player).get(reverse("items:index", args=[club.slug])).content.decode()
    assert "OldTrait" not in html
    assert "Alpha" in html and "zeta" in html


def test_item_picker(login, club, club_admin, tagged):
    r = login(club_admin).get(reverse("items:picker_search", args=[club.slug]) + "?q=Thing")
    html = r.content.decode()
    assert "OldTrait" not in html
    assert html.index("Alpha") < html.index("zeta")


def test_magic_picker_results(tagged):
    html = render_to_string(
        "starting_equipment/magic/_picker_results.html",
        {"items": [tagged], "query": "", "pick_url": "/x/", "rarity_label": "common"},
    )
    assert "OldTrait" not in html
    assert html.index("Alpha") < html.index("zeta")


def test_card_queries_do_not_grow(club, django_assert_max_num_queries):
    pairs = []
    for n in range(3):
        item = Item.objects.create(club=club, name=f"I{n}", value_cp=1)
        item.tags.add(ItemTagFactory.create(club))
        pairs.append((Item.objects.get(pk=item.pk), 1))
    with django_assert_max_num_queries(3):
        for card in build_cards(pairs):
            render_to_string("player_characters/characters/_item_card.html", {"card": card})
