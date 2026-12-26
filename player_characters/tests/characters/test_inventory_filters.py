import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.favorites import set_favorite
from player_characters.inventory_groups import filter_chips, gear_value
from player_characters.junk import set_junk

pytestmark = [pytest.mark.story("U1663"), pytest.mark.django_db]


def give(character, item):
    record(character, "award", [Line(item=item, quantity=1)])


def sheet(login, player, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(player).get(url, {"tab": "inventory"})


def row(group="pack", magic=False, sale=False, value=0):
    return {
        "group": group,
        "junk_qty": 1 if group == "junk" else 0,
        "is_magic": magic,
        "for_sale": sale,
        "value_cp": value,
    }


def test_chip_counts_and_zero_chips_are_dropped():
    rows = [row("worn", magic=True), row("favorites"), row("junk", sale=True), row()]
    chips = {c["key"]: c["count"] for c in filter_chips(rows, 2)}
    assert chips == {"all": 6, "worn": 1, "favorites": 1, "magic": 1, "for_sale": 1, "junk": 1}
    assert "magic" not in {c["key"] for c in filter_chips([row("worn"), row()], 0)}


def test_junk_chip_counts_partly_junk_rows():
    partly = row("pack")
    partly["junk_qty"] = 5
    chips = {c["key"]: c["count"] for c in filter_chips([partly, row("junk"), row()], 0)}
    assert chips["junk"] == 2
    assert "junk" not in {c["key"] for c in filter_chips([row(), row("worn")], 0)}


def test_a_lone_all_chip_is_dropped():
    assert filter_chips([row()], 0) == []


def test_gear_value_sums_every_row():
    assert gear_value([row(value=100), row("junk", value=50), row(value=None)]) == "1 gp 5 sp"


def test_tab_shows_chips_value_and_every_row(club, login, player, character):
    ring = Item.objects.create(club=club, name="Ring of Luck", value_cp=1000, rarity="rare")
    boots = Item.objects.create(club=club, name="Old Boots", value_cp=40)
    cup = Item.objects.create(club=club, name="Tin Cup", value_cp=10)
    for item in (ring, boots, cup):
        give(character, item)
    set_junk(character, boots, 1, player)
    set_favorite(character, cup, True)
    html = sheet(login, player, club, character).content.decode()
    assert 'aria-label="Filter items"' in html
    for key in ("all", "favorites", "magic", "junk"):
        assert f'data-inv-filter="{key}"' in html
    assert 'data-inv-filter="worn"' not in html
    assert 'data-inv-filter="for_sale"' not in html
    assert "Gear value: 10 gp 5 sp" in html
    for name in ("Ring of Luck", "Old Boots", "Tin Cup"):
        assert name in html


def test_meter_only_with_known_capacity(club, login, player, character):
    give(character, Item.objects.create(club=club, name="Rope", value_cp=10))
    html = sheet(login, player, club, character).content.decode()
    resp_capacity = sheet(login, player, club, character).context["carrying_capacity_hundredths"]
    assert ("<meter" in html) == bool(resp_capacity)
    if resp_capacity:
        assert 'class="wm-carry-bar no-print"' in html
