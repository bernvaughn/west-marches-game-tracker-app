import datetime

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from items.models import Item
from items.tests.factories import make_enchantment, make_generated_item
from ledger.coins import split_copper
from ledger.models import LedgerEntry, LootParcel
from ledger.services import coin_balance, item_quantities

pytestmark = pytest.mark.django_db


def bulk_award_url(club):
    return reverse("characters:bulk_award", kwargs={"club_slug": club.slug})


def coin_fields(pk, cp):
    """Return dict of four coin fields for a character from a copper amount."""
    pp, gp, sp, copper = split_copper(cp)
    return {
        f"award_{pk}-coins_pp": str(pp),
        f"award_{pk}-coins_gp": str(gp),
        f"award_{pk}-coins_sp": str(sp),
        f"award_{pk}-coins_cp": str(copper),
    }


def bulk_payload(characters, items, coins=None, note="Party loot", date="2025-01-15"):
    """Build POST payload for bulk award."""
    data = {
        "note": note,
        "date": date,
        "characters": [str(c.pk) for c in characters],
    }
    if coins:
        for c, cp in coins.items():
            data.update(coin_fields(c.pk, cp))
    for c, item_lines in items.items():
        prefix = f"items_{c.pk}"
        data[f"{prefix}-TOTAL_FORMS"] = "3"
        data[f"{prefix}-INITIAL_FORMS"] = "0"
        data[f"{prefix}-MIN_NUM_FORMS"] = "0"
        data[f"{prefix}-MAX_NUM_FORMS"] = "3"
        for i, (item, qty) in enumerate(item_lines):
            data[f"{prefix}-{i}-item_id"] = str(item.pk)
            data[f"{prefix}-{i}-quantity"] = str(qty)
    return data


def entries(character):
    return LedgerEntry.objects.filter(character=character).order_by("pk")


def bulk_payload_many_items(
    character, items, num_rows, coins=None, note="Party loot", date="2025-01-15"
):
    """Build POST payload for bulk award with many item rows."""
    data = {
        "note": note,
        "date": date,
        "characters": [str(character.pk)],
    }
    if coins is not None:
        data.update(coin_fields(character.pk, coins))
    prefix = f"items_{character.pk}"
    data[f"{prefix}-TOTAL_FORMS"] = str(num_rows)
    data[f"{prefix}-INITIAL_FORMS"] = "0"
    data[f"{prefix}-MIN_NUM_FORMS"] = "0"
    data[f"{prefix}-MAX_NUM_FORMS"] = str(num_rows)
    for i, (item, qty) in enumerate(items):
        data[f"{prefix}-{i}-item_id"] = str(item.pk)
        data[f"{prefix}-{i}-quantity"] = str(qty)
    return data


@pytest.mark.story("S8")
def test_bulk_award_get(login, game_master, club, character, second_character, item):
    c = login(game_master)
    r = c.get(bulk_award_url(club))
    assert r.status_code == 200
    assert "Award loot to party" in r.content.decode()
    assert character.name in r.content.decode()
    assert second_character.name in r.content.decode()


@pytest.mark.story("U567")
def test_award_loot_is_the_only_primary_action_with_a_parcel(login, game_master, club, character):
    LootParcel.objects.create(club=club, name="Goblin hoard", coins=50)
    response = login(game_master).get(bulk_award_url(club))
    main = BeautifulSoup(response.content, "html.parser").main

    assert [button.get_text(strip=True) for button in main.select(".btn-primary")] == ["Award loot"]
    assert main.select_one("button.btn-outline-secondary", string="Fill from parcel")
    assert main.select_one("h2.mt-4", string="Characters")


@pytest.mark.story("U567")
def test_bulk_award_enchanted_item_buttons_are_secondary(login, game_master, club, character):
    response = login(game_master).get(bulk_award_url(club))
    buttons = BeautifulSoup(response.content, "html.parser").select(
        ".wm-item-picker-enchanted-open"
    )
    assert buttons
    for button in buttons:
        assert "btn-outline-secondary" in button["class"]
        assert "btn-outline-primary" not in button["class"]


@pytest.mark.story("S8")
def test_bulk_award_coins_to_multiple(login, game_master, club, character, second_character):
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        bulk_payload(
            [character, second_character],
            {},
            coins={character: 500, second_character: 300},
        ),
    )
    assert r.status_code == 302
    assert coin_balance(character) == 500
    assert coin_balance(second_character) == 300
    e1 = entries(character).get()
    e2 = entries(second_character).get()
    assert e1.kind == "award" and e2.kind == "award"
    assert e1.note == "Party loot" and e2.note == "Party loot"
    assert e1.date == datetime.date(2025, 1, 15)
    assert e2.date == datetime.date(2025, 1, 15)


@pytest.mark.story("S8")
def test_bulk_award_items_to_multiple(
    login, game_master, club, character, second_character, item, second_item
):
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        bulk_payload(
            [character, second_character],
            {character: [(item, 2)], second_character: [(second_item, 1)]},
        ),
    )
    assert r.status_code == 302
    assert item_quantities(character)[item.pk] == 2
    assert item_quantities(second_character)[second_item.pk] == 1


@pytest.mark.story("S8")
def test_bulk_award_coins_and_items_mixed(
    login, game_master, club, character, second_character, item, second_item
):
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        bulk_payload(
            [character, second_character],
            {character: [(item, 2)], second_character: [(second_item, 1)]},
            coins={character: 500, second_character: 300},
        ),
    )
    assert r.status_code == 302
    assert coin_balance(character) == 500
    assert coin_balance(second_character) == 300
    assert item_quantities(character)[item.pk] == 2
    assert item_quantities(second_character)[second_item.pk] == 1


@pytest.mark.story("S8")
def test_bulk_award_redirects_to_ledger(login, game_master, club, character, second_character):
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        bulk_payload(
            [character, second_character],
            {},
            coins={character: 500},
        ),
    )
    assert r.status_code == 302
    assert "ledger" in r.url
    assert f"character={character.pk}" in r.url or f"character={second_character.pk}" in r.url


@pytest.mark.story("S8")
@pytest.mark.parametrize("who", ["game_master", "club_admin", "site_admin"])
def test_bulk_award_permissions(request, login, club, character, who):
    user = request.getfixturevalue(who)
    c = login(user)
    r = c.get(bulk_award_url(club))
    assert r.status_code == 200


@pytest.mark.story("S8")
def test_bulk_award_player_forbidden(login, player, club, character):
    c = login(player)
    r = c.get(bulk_award_url(club))
    assert r.status_code == 403
    r = c.post(bulk_award_url(club), {"note": "test", "date": "2025-01-15"})
    assert r.status_code == 403


@pytest.mark.story("S8")
def test_bulk_award_cross_club(login, game_master, club, character, foreign_item):
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        bulk_payload(
            [character],
            {character: [(foreign_item, 1)]},
        ),
    )
    assert r.status_code == 200
    assert not entries(character).exists()


@pytest.mark.story("S8")
def test_bulk_award_no_characters_selected(login, game_master, club, character):
    """Test that selecting no characters shows an error."""
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        {
            "note": "test",
            "date": "2025-01-15",
        },
    )
    assert r.status_code == 200
    assert "Select at least one character" in r.content.decode()


@pytest.mark.story("S8")
def test_bulk_award_empty_amounts(login, game_master, club, character):
    """Test that empty coins/items shows an error."""
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        {
            "note": "test",
            "date": "2025-01-15",
            "characters": [str(character.pk)],
        },
    )
    assert r.status_code == 200
    assert "at least one" in r.content.decode()


@pytest.mark.story("S8")
def test_bulk_award_bad_coins_returns_400(login, game_master, club, character):
    """Non-integer per-character coins produce a form error and a 400, not a 500."""
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        {
            "note": "x",
            "date": "2025-01-15",
            "characters": [str(character.pk)],
            f"award_{character.pk}-coins_gp": "not-a-number",
        },
    )
    assert r.status_code == 400
    assert "are not whole numbers" in r.content.decode()
    assert not entries(character).exists()


@pytest.mark.story("S8")
def test_bulk_award_bad_quantity_returns_400(login, game_master, club, character, item):
    """Non-integer per-character quantity produces a form error and a 400, not a 500."""
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        {
            "note": "x",
            "date": "2025-01-15",
            "characters": [str(character.pk)],
            f"items_{character.pk}-TOTAL_FORMS": "3",
            f"items_{character.pk}-INITIAL_FORMS": "0",
            f"items_{character.pk}-MIN_NUM_FORMS": "0",
            f"items_{character.pk}-MAX_NUM_FORMS": "3",
            f"items_{character.pk}-0-item_id": str(item.pk),
            f"items_{character.pk}-0-quantity": "not-a-number",
        },
    )
    assert r.status_code == 400
    assert "is not a whole number" in r.content.decode()
    assert not entries(character).exists()


@pytest.mark.story("S8")
def test_bulk_award_quantity_min_one_rejected(login, game_master, club, character, item):
    """Quantity below 1 is rejected by the formset path, not silently swallowed."""
    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        {
            "note": "x",
            "date": "2025-01-15",
            "characters": [str(character.pk)],
            f"items_{character.pk}-TOTAL_FORMS": "3",
            f"items_{character.pk}-INITIAL_FORMS": "0",
            f"items_{character.pk}-MIN_NUM_FORMS": "0",
            f"items_{character.pk}-MAX_NUM_FORMS": "3",
            f"items_{character.pk}-0-item_id": str(item.pk),
            f"items_{character.pk}-0-quantity": "0",
        },
    )
    assert r.status_code == 200
    assert "quantity" in r.content.decode().lower()
    assert not entries(character).exists()


@pytest.mark.story("U212")
def test_bulk_award_generated_item(login, game_master, club, character, item):
    """A GM can award a generated enchanted item (e.g. 'Longsword +1') via bulk award."""
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(item, enchantment)

    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        bulk_payload(
            [character],
            {character: [(gen, 1)]},
        ),
    )
    assert r.status_code == 302
    assert item_quantities(character)[gen.pk] == 1


@pytest.mark.story("U212")
def test_bulk_award_stacked_enchanted_ammunition(login, game_master, club, character):
    """Stacked enchanted ammunition keeps unit quantities in the ledger."""
    base = Item.objects.create(
        club=club, name="Arrows", value_cp=100, is_stacked=True, unit_name="arrow", value_units=20
    )
    enchantment = make_enchantment(club, name_pattern="{base} +1")
    gen = make_generated_item(base, enchantment)

    c = login(game_master)
    r = c.post(
        bulk_award_url(club),
        bulk_payload(
            [character],
            {character: [(gen, 20)]},
        ),
    )
    assert r.status_code == 302
    assert item_quantities(character)[gen.pk] == 20


@pytest.mark.story("U212")
def test_bulk_award_page_has_enchanted_picker_attrs(login, game_master, club, character):
    """The award page HTML contains data-enchanted-open and data-enchantment-*-url attributes."""
    c = login(game_master)
    r = c.get(bulk_award_url(club))
    assert r.status_code == 200
    html = r.content.decode()
    # Per-row picker has the enchanted flow enabled
    assert "data-enchanted-open" in html
    assert "data-enchantments-url" in html
    assert "data-enchantment-bases-url" in html
    assert "data-enchantment-resolve-url" in html
    # The row template also carries the enchanted attributes
    assert 'id="item-picker-row-template"' in html
    assert "data-enchanted-open" in html
