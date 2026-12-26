import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk
from player_items.models import PlayerItem

pytestmark = [pytest.mark.story("U866"), pytest.mark.django_db]


def _inventory(html):
    start = html.index('id="sheet-inventory"')
    return html[start : html.index("</section>", start)]


@pytest.fixture
def page(login, player, club, character):
    def get():
        url = reverse("characters:detail", args=[club.slug, character.pk])
        return _inventory(login(player).get(url).content.decode())

    return get


def test_controls_render_after_the_list_in_order(page, club, character, player):
    junk = Item.objects.create(club=club, name="Old Rope", value_cp=10)
    record(character, "award", [Line(item=junk, quantity=2)])
    set_junk(character, junk, 2, player)
    PlayerItem.objects.create(club=club, character=character, name="Handkerchief", quantity=1)
    html = page()
    add_url = reverse("player_items:add", args=[club.slug, character.pk])
    marks = [
        html.index('id="shop-open"'),
        html.index("wm-sheet-inventory"),
        html.index("wm-sheet-inventory-actions"),
        html.index("Ask for missing rewards"),
        html.index(add_url),
    ]
    assert marks == sorted(marks)
    assert html.index("Handkerchief") < marks[2]
    assert html.index("Sell all") < marks[2]


def test_empty_inventory_still_shows_buttons_after_empty_line(page):
    html = page()
    assert html.index("No items yet.") < html.index("wm-sheet-inventory-actions")
    assert "Ask for missing rewards" in html
    assert 'id="shop-open"' in html


def test_non_owner_sees_no_rewards_button(login, game_master, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    html = _inventory(login(game_master).get(url).content.decode())
    assert "Ask for missing rewards" not in html
