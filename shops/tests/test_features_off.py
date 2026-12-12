"""Cross-feature rule: sell junk is not allowed with shops off (U235, Q4).

Junk marking stays (inventory is always on); only selling stops.
"""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from accounts.features import set_feature
from ledger.models import LedgerEntry
from ledger.services import Line, record
from shops.models import ShopStock
from shops.selling import SellLineError, ShopsOff, sell, sell_many

pytestmark = [pytest.mark.django_db, pytest.mark.story("U235")]


def _loot(character, item):
    record(character, "award", [Line(item=item, quantity=3)])
    return item


# --- sell service ----------------------------------------------------------


def test_sell_raises_shops_off_when_shops_off(
    character, shop, always_open, club_features_off, item
):
    """With shops off, sell raises ShopsOff and writes no ledger entry."""
    club_features_off(character.club, "shops")
    loot = _loot(character, item)
    before = LedgerEntry.objects.count()
    with pytest.raises(ShopsOff):
        sell(character, shop, loot, 1)
    assert LedgerEntry.objects.count() == before


def test_sell_many_raises_shops_off_when_shops_off(
    character, shop, always_open, club_features_off, item
):
    """sell_many wraps the ShopsOff from sell in SellLineError and writes no ledger entry."""
    club_features_off(character.club, "shops")
    _loot(character, item)
    before = LedgerEntry.objects.count()
    with pytest.raises(SellLineError) as exc:
        sell_many(character, shop, [(item, 1)])
    assert isinstance(exc.value.__cause__, ShopsOff)
    assert LedgerEntry.objects.count() == before
    assert not ShopStock.objects.filter(shop=shop).exists()  # stock untouched


def test_sell_works_after_switch_on(character, shop, always_open, club_features_off, item):
    """After switching shops back on, selling works again."""
    club_features_off(character.club, "shops")
    loot = _loot(character, item)
    with pytest.raises(ShopsOff):
        sell(character, shop, loot, 1)
    set_feature(character.club, "shops", True)
    before = LedgerEntry.objects.count()
    entry = sell(character, shop, loot, 1)
    assert entry.kind == "sale"
    assert LedgerEntry.objects.count() == before + 1


# --- dashboard quick actions ----------------------------------------------


def test_quick_action_sell_junk_404_when_shops_off(login, club_admin, club, club_features_off):
    """The sell-junk quick action (accounts namespace) returns the turned-off page."""
    club_features_off(club, "shops")
    client = login(club_admin)
    response = client.get(reverse("accounts:quick_action_sell_junk", args=[club.slug]))
    assert response.status_code == 404
    assert "turned off" in response.content.decode().lower()


def test_quick_action_buy_potions_404_when_shops_off(login, club_admin, club, club_features_off):
    """The buy-potions quick action (accounts namespace) returns the turned-off page."""
    club_features_off(club, "shops")
    client = login(club_admin)
    response = client.get(reverse("accounts:quick_action_buy_potions", args=[club.slug]))
    assert response.status_code == 404
    assert "turned off" in response.content.decode().lower()


# --- sheet button ---------------------------------------------------------


def test_sheet_can_sell_junk_false_when_shops_off(
    login, player, club, club_features_off, character
):
    """With shops off, the sheet hides the Sell junk button."""
    club_features_off(club, "shops")
    client = login(player)
    response = client.get(reverse("characters:detail", args=[club.slug, character.pk]))
    assert response.status_code == 200
    assert response.context["can_sell_junk"] is False


def test_sheet_can_sell_junk_true_when_shops_on(login, player, club, character):
    """With shops on, the sheet shows the Sell junk button for the selected character."""
    client = login(player)
    response = client.get(reverse("characters:detail", args=[club.slug, character.pk]))
    assert response.status_code == 200
    assert response.context["can_sell_junk"] is True


# --- seed command ----------------------------------------------------------


def test_seed_general_store_skips_when_shops_off(club, club_features_off):
    """With shops off, the command prints a skip line and creates nothing."""
    club_features_off(club, "shops")
    out = StringIO()
    call_command("seed_general_store", "--club", club.slug, stdout=out)
    assert "Shops are off for this club; skipped" in out.getvalue()
    assert not ShopStock.objects.filter(shop__club=club).exists()
