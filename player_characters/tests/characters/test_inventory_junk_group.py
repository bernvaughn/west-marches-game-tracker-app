import pytest
from django.urls import reverse

from items.models import Item
from ledger.services import Line, record
from player_characters.junk import set_junk

pytestmark = [pytest.mark.story("U1763"), pytest.mark.django_db]


def give(character, item, quantity=1):
    record(character, "award", [Line(item=item, quantity=quantity)])


def sheet(login, player, club, character):
    url = reverse("characters:detail", args=[club.slug, character.pk])
    return login(player).get(url, {"tab": "inventory"})


@pytest.fixture
def stocked(club, character, player):
    boots = Item.objects.create(club=club, name="Old Boots", value_cp=100)
    cup = Item.objects.create(club=club, name="Tin Cup", value_cp=50)
    give(character, boots)
    give(character, cup, 3)
    set_junk(character, boots, 1, player)
    set_junk(character, cup, 2, player)
    return boots, cup


def test_fold_lists_full_and_partial_junk(login, player, club, character, stocked):
    boots, cup = stocked
    resp = sheet(login, player, club, character)
    fold = resp.context["junk_fold"]
    assert fold.count == 3
    assert fold.value_cp == 200
    assert [r["item"] for r in fold.rows] == [boots, cup]
    pack = [r["item"].name for g in resp.context["inventory_groups"] for r in g["rows"]]
    assert pack == ["Tin Cup"]
    html = resp.content.decode()
    assert f'id="inventory-junk-row-{cup.pk}"' in html
    assert f'id="inventory-junk-row-{boots.pk}"' not in html
    assert "Junk &times;2" in html
    assert "Junk: 3 items" in html


def test_junk_chip_counts_items_and_hides_at_zero(login, player, club, character, stocked):
    chips = {
        c["key"]: c["count"]
        for c in sheet(login, player, club, character).context["inventory_filters"]
    }
    assert chips["junk"] == 2
    for item in stocked:
        set_junk(character, item, 0, player)
    resp = sheet(login, player, club, character)
    assert resp.context["junk_fold"] is None
    assert 'data-inv-filter="junk"' not in resp.content.decode()


def test_sell_all_shows_only_when_selling_is_allowed(login, player, club, character, stocked):
    resp = sheet(login, player, club, character)
    assert resp.context["can_sell_junk"] is True
    assert "wm-inv-sell-all" in resp.content.decode()


def test_sell_all_hidden_when_selling_is_blocked(
    login, player, club, character, stocked, monkeypatch
):
    monkeypatch.setattr(
        "player_characters.sheet_context.sell_block_reason", lambda c: "Finish your starting items."
    )
    resp = sheet(login, player, club, character)
    assert resp.context["can_sell_junk"] is False
    html = resp.content.decode()
    assert "wm-inv-sell-all" not in html
    assert "Junk: 3 items" in html
