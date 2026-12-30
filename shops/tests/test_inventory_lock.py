"""Tests that the inventory lock blocks shop paths for locked characters."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.junk import set_junk as set_junk_service
from player_characters.life import (
    InventoryLocked,
    archive,
    inventory_lock_reason,
    inventory_lock_url,
    require_can_buy,
    require_can_sell,
    sell_block_reason,
)
from player_characters.models import Character, JunkMark
from player_characters.player_shop import PlayerShopError, buy_from, has_listing, listed_rows
from shops.buying import buy as buy_service
from shops.selling import sell, sell_many
from shops.services.junk_selling import sell_junk_post

pytestmark = [pytest.mark.story("U195-U196"), pytest.mark.django_db]


# ---------------------------------------------------------------------------
# Service-level: buy, sell, sell_many raise InventoryLocked
# ---------------------------------------------------------------------------


def test_service_buy_blocked_for_locked(locked_character, shop, always_open, stock, player):
    """buy() raises InventoryLocked for a locked character."""
    with pytest.raises(InventoryLocked) as exc:
        buy_service(locked_character, stock, 1, actor=player)
    assert "cannot trade yet" in str(exc.value)
    assert exc.value.url != ""


def test_service_sell_blocked_for_locked(locked_character, shop, always_open, item, player):
    """sell() raises InventoryLocked for a locked character."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    with pytest.raises(InventoryLocked):
        sell(locked_character, shop, item, 1, actor=player)


def test_service_sell_many_blocked_for_locked(locked_character, shop, always_open, item, player):
    """sell_many() raises InventoryLocked for a locked character."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    with pytest.raises(InventoryLocked):
        sell_many(locked_character, shop, [(item, 1)], actor=player)


def test_service_set_junk_blocked_for_locked(locked_character, item, player):
    """set_junk() raises InventoryLocked for a locked character."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    with pytest.raises(InventoryLocked):
        set_junk_service(locked_character, item, 1, player)


def test_service_buy_from_blocked_for_locked_buyer(
    locked_character, shop, always_open, item, player, other_player
):
    """buy_from() raises InventoryLocked for a locked buyer."""
    seller_owner = Membership.objects.get(user=other_player, club=locked_character.club)
    seller = Character.objects.create(
        club=locked_character.club,
        owner=seller_owner,
        name="Seller",
        shop_open=True,
    )
    record(seller, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=seller, item=item, quantity=1)
    with pytest.raises(InventoryLocked):
        buy_from(locked_character, seller, item, 1, actor=player)


def test_service_buy_from_blocked_for_locked_seller(locked_character, shop, item, player):
    """buy_from() raises PlayerShopError (no link) for a locked seller."""
    buyer = Character.objects.create(
        club=locked_character.club,
        owner=locked_character.owner,
        name="Buyer",
    )
    record(buyer, "award", [Line(coins=1000)])
    record(locked_character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    locked_character.shop_open = True
    locked_character.save()
    with pytest.raises(PlayerShopError) as exc:
        buy_from(buyer, locked_character, item, 1, actor=player)
    assert "stall is closed" in str(exc.value).lower()


def test_service_sell_junk_post_blocked_for_locked(
    locked_character, shop, always_open, item, player, rf
):
    """sell_junk_post() returns lock error for a locked character."""
    from django.http import QueryDict

    record(locked_character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    url = reverse("shops:sell_junk", args=[locked_character.club.slug, shop.pk])
    request = rf.post(url)
    request.user = player
    request.club = locked_character.club
    data = QueryDict("", mutable=True)
    data.setlist("item", [str(item.pk)])
    data[f"qty_{item.pk}"] = "1"
    error, posted, entries = sell_junk_post(request, locked_character, shop, data)
    assert error is not None
    assert "cannot trade yet" in error
    assert entries is None


# ---------------------------------------------------------------------------
# Service-level: locked seller's listed_rows returns []
# ---------------------------------------------------------------------------


def test_listed_rows_empty_for_locked_seller(locked_character, item, player):
    """listed_rows() returns [] for a locked seller (stall lists nothing)."""
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    locked_character.shop_open = True
    locked_character.save()
    assert listed_rows(locked_character) == []


def test_has_listing_false_for_locked_seller(locked_character, item, player):
    """has_listing() is False for a locked seller."""
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    locked_character.shop_open = True
    locked_character.save()
    assert has_listing(locked_character) is False


# ---------------------------------------------------------------------------
# Service-level: unlocked characters still work
# ---------------------------------------------------------------------------


def test_service_buy_works_for_unlocked(character, shop, always_open, stock, player):
    """buy() works for an unlocked character."""
    record(character, "award", [Line(coins=1000)])
    entry = buy_service(character, stock, 1, actor=player)
    assert entry is not None


def test_service_sell_works_for_unlocked(character, shop, always_open, item, player):
    """sell() works for an unlocked character."""
    record(character, "award", [Line(item=item, quantity=1)])
    entry = sell(character, shop, item, 1, actor=player)
    assert entry is not None


def test_service_set_junk_works_for_unlocked(character, item, player):
    """set_junk() works for an unlocked character."""
    record(character, "award", [Line(item=item, quantity=1)])
    mark = set_junk_service(character, item, 1, player)
    assert mark is not None


# ---------------------------------------------------------------------------
# Lock reason: magic step open
# ---------------------------------------------------------------------------


def test_lock_reason_magic_step_open(locked_character, club, player):
    """When regular claim done but magic step open, lock text names magic."""
    from starting_equipment.models import (
        MagicEntitlement,
        MagicStartingSlot,
        StartingEquipmentTemplate,
    )

    locked_character.starting_equipment_claimed = True
    locked_character.level = 3
    locked_character.save()

    template = StartingEquipmentTemplate.objects.get(club=club, name="Default")
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )
    MagicStartingSlot.objects.create(
        character=locked_character,
        rarity="common",
        position=1,
        state=MagicStartingSlot.State.OPEN,
    )

    reason = inventory_lock_reason(locked_character)
    assert "magic starting items" in reason
    url = inventory_lock_url(locked_character)
    assert "magic" in url


# ---------------------------------------------------------------------------
# Dead or archived vs lock
# ---------------------------------------------------------------------------


def test_archived_wins_over_lock_for_sell(locked_character, player):
    """Archived reason wins over lock in sell_block_reason."""
    membership = Membership.objects.get(user=player, club=locked_character.club)
    archive(locked_character, by=membership)
    reason = sell_block_reason(locked_character)
    assert reason == "Locked is archived"


# ---------------------------------------------------------------------------
# Admin mark lifts the lock
# ---------------------------------------------------------------------------


def test_admin_mark_lifts_lock_for_buy(
    locked_character, shop, always_open, stock, site_admin, player
):
    """Admin mark done lifts the lock, buy works."""
    locked_character.starting_items_marked_done_by = site_admin
    locked_character.starting_items_marked_done_at = timezone.now()
    locked_character.save()

    assert inventory_lock_reason(locked_character) == ""
    require_can_buy(locked_character)  # should not raise


# ---------------------------------------------------------------------------
# require_can_sell / require_can_buy raise InventoryLocked for locked character
# ---------------------------------------------------------------------------


def test_require_can_sell_raises_for_locked(locked_character):
    """require_can_sell raises InventoryLocked for a locked character."""
    with pytest.raises(InventoryLocked):
        require_can_sell(locked_character)


def test_require_can_buy_raises_for_locked(locked_character):
    """require_can_buy raises InventoryLocked for a locked character."""
    with pytest.raises(InventoryLocked):
        require_can_buy(locked_character)


# ---------------------------------------------------------------------------
# View-level: sell POST flashes claim URL
# ---------------------------------------------------------------------------


def test_sell_post_flashes_claim_url(locked_character, shop, always_open, item, player, login):
    """Sell POST to a locked character flashes the lock text with claim URL anchor."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    client = login(player)
    url = reverse("shops:sell_item", args=[locked_character.club.slug, shop.pk, item.pk])
    resp = client.post(url, {"quantity": 1, "confirmed": "1"})
    assert resp.status_code == 302
    # Follow the redirect to see the flashed message on the shop detail page
    follow = client.get(resp.url)
    content = follow.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content


# ---------------------------------------------------------------------------
# View-level: buy modal GET/POST shows lock text and link
# ---------------------------------------------------------------------------


def test_buy_modal_get_shows_lock(locked_character, shop, always_open, stock, player, login):
    """Buy modal GET for a locked character shows lock text and claim link anchor."""
    client = login(player)
    url = reverse("shops:buy", args=[locked_character.club.slug, shop.pk, stock.pk])
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content


# ---------------------------------------------------------------------------
# View-level: buy modal POST shows lock text and link anchor
# ---------------------------------------------------------------------------


def test_buy_modal_post_shows_lock(locked_character, shop, always_open, stock, player, login):
    """Buy modal POST for a locked character re-renders error with claim link anchor."""
    client = login(player)
    url = reverse("shops:buy", args=[locked_character.club.slug, shop.pk, stock.pk])
    resp = client.post(url, {"quantity": 1, "confirmed": "1"})
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content


def test_buy_card_shows_lock(locked_character, shop, always_open, stock, player, login):
    """Shop page Buy cell shows lock text, claim link anchor, and no Buy button."""
    client = login(player)
    url = reverse("shops:detail", args=[locked_character.club.slug, shop.pk])
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content


# ---------------------------------------------------------------------------
# View-level: inventory panel hides Sell buttons when locked
# ---------------------------------------------------------------------------


def test_inventory_panel_hides_sell_buttons(
    locked_character, shop, always_open, item, player, login
):
    """Inventory panel on shop page hides Sell buttons for a locked character."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    client = login(player)
    url = reverse("shops:detail", args=[locked_character.club.slug, shop.pk])
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "cannot trade yet" in content
    assert 'aria-label="Sell "' not in content
    assert "Sell junk" not in content


# ---------------------------------------------------------------------------
# View-level: junk modal GET/POST shows lock text and link
# ---------------------------------------------------------------------------


def test_junk_modal_get_shows_lock(locked_character, shop, always_open, item, player, login):
    """Junk modal GET for a locked character shows lock text, claim link, no sell button."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    client = login(player)
    url = reverse("shops:sell_junk", args=[locked_character.club.slug, shop.pk])
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content
    assert "Sell ticked items" not in content


# ---------------------------------------------------------------------------
# View-level: junk modal POST shows lock text and link anchor
# ---------------------------------------------------------------------------


def test_junk_modal_post_shows_lock(locked_character, shop, always_open, item, player, login):
    """Junk modal POST for a locked character redirects with flash containing claim link anchor."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    before = LedgerEntry.objects.count()
    client = login(player)
    url = reverse("shops:sell_junk", args=[locked_character.club.slug, shop.pk])
    resp = client.post(url, {"item": str(item.pk), f"qty_{item.pk}": "1"})
    assert resp.status_code == 302
    follow = client.get(resp.url)
    content = follow.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content
    assert LedgerEntry.objects.count() == before


# ---------------------------------------------------------------------------
# View-level: character_junk GET/POST shows lock text and link
# ---------------------------------------------------------------------------


def test_character_junk_get_shows_lock(locked_character, shop, item, player, login):
    """character_junk GET redirects with flash for a locked character."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    client = login(player)
    url = reverse(
        "characters:junk", args=[locked_character.club.slug, locked_character.pk, item.pk]
    )
    resp = client.get(url)
    assert resp.status_code == 302
    # Follow redirect to see the flash on the sheet page
    follow = client.get(resp.url)
    content = follow.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content


# ---------------------------------------------------------------------------
# View-level: character_junk POST shows lock text and link anchor
# ---------------------------------------------------------------------------


def test_character_junk_post_shows_lock(locked_character, shop, item, player, login):
    """character_junk POST for a locked character flashes error with claim link anchor."""
    record(locked_character, "award", [Line(item=item, quantity=1)])
    before = LedgerEntry.objects.count()
    client = login(player)
    url = reverse(
        "characters:junk", args=[locked_character.club.slug, locked_character.pk, item.pk]
    )
    resp = client.post(url, {"quantity": 1})
    assert resp.status_code == 302
    follow = client.get(resp.url)
    content = follow.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content
    assert LedgerEntry.objects.count() == before


# ---------------------------------------------------------------------------
# View-level: player-shop buyer modal shows lock text and link
# ---------------------------------------------------------------------------


@pytest.mark.story("U239501")
def test_player_shop_buy_modal_shows_lock(
    locked_character, shop, always_open, item, player, other_player, login
):
    """Player-shop detail shows lock reason instead of Buy button for locked buyer."""
    from player_characters.models import Character, JunkMark, SelectedCharacter

    # Seller owned by other_player lists an item.
    seller_owner = Membership.objects.get(user=other_player, club=locked_character.club)
    seller = Character.objects.create(
        club=locked_character.club,
        owner=seller_owner,
        name="Seller",
        shop_open=True,
    )
    record(seller, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=seller, item=item, quantity=1)

    client = login(player)
    SelectedCharacter.objects.update_or_create(
        membership=locked_character.owner, defaults={"character": locked_character}
    )
    url = reverse("shops:player_shop", args=[locked_character.club.slug, seller.pk])
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert 'Claim your starting equipment first. <a class="wm-lock-link"' in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content


# ---------------------------------------------------------------------------
# View-level: player-shop buy POST shows lock text and link anchor
# ---------------------------------------------------------------------------


def test_player_shop_buy_post_shows_lock(
    locked_character, shop, always_open, item, player, other_player, login
):
    """Player-shop buy POST for a locked buyer redirects with claim link anchor."""
    from player_characters.models import Character, JunkMark, SelectedCharacter

    # Seller owned by other_player lists an item.
    seller_owner = Membership.objects.get(user=other_player, club=locked_character.club)
    seller = Character.objects.create(
        club=locked_character.club,
        owner=seller_owner,
        name="Seller",
        shop_open=True,
    )
    record(seller, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=seller, item=item, quantity=1)
    before = LedgerEntry.objects.count()

    client = login(player)
    SelectedCharacter.objects.update_or_create(
        membership=locked_character.owner, defaults={"character": locked_character}
    )
    url = reverse(
        "shops:player_shop_buy",
        args=[locked_character.club.slug, seller.pk, item.pk],
    )
    resp = client.post(url, {"quantity": 1})
    assert resp.status_code == 302
    follow = client.get(resp.url)
    content = follow.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content
    assert LedgerEntry.objects.count() == before


# ---------------------------------------------------------------------------
# View-level: locked seller's stall - 404 for others, notice for owner
# ---------------------------------------------------------------------------


def test_locked_seller_stall_404_for_others(
    locked_character, shop, item, player, login, other_player
):
    """A locked seller's stall returns 404 for other players."""
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    locked_character.shop_open = True
    locked_character.save()
    client = login(other_player)
    url = reverse("shops:player_shop", args=[locked_character.club.slug, locked_character.pk])
    resp = client.get(url)
    assert resp.status_code == 404


def test_locked_seller_stall_notice_for_owner(locked_character, shop, item, player, login):
    """A locked seller's stall shows a notice with claim link anchor for the owner."""
    JunkMark.objects.create(character=locked_character, item=item, quantity=1)
    locked_character.shop_open = True
    locked_character.save()
    client = login(player)
    url = reverse("shops:player_shop", args=[locked_character.club.slug, locked_character.pk])
    resp = client.get(url)
    assert resp.status_code == 200
    content = resp.content.decode()
    assert "cannot trade yet" in content
    claim_url = reverse("characters:detail", args=[locked_character.club.slug, locked_character.pk])
    assert f'href="{claim_url}"' in content
    assert "Claim your starting items" in content
