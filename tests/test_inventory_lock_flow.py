"""Full flow test: create character → see it locked → claim → see it unlocked."""

import pytest
from django.urls import reverse
from django.utils import timezone

from character_options.models import CharacterClass
from items.models import Item
from items.rarity import Rarity
from ledger.services import Line, record
from player_characters.life import inventory_lock_reason, inventory_lock_url
from player_characters.models import Character
from shops.models import Rotation, Shop
from starting_equipment.lock import mark_starting_items_done
from starting_equipment.magic import (
    magic_claim_done,
)
from starting_equipment.models import (
    MagicEntitlement,
    MagicStartingSlot,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.story("U195-U196"), pytest.mark.django_db]


def _make_open_shop(club, name="Test Shop"):
    """Create a shop with an open rotation for today."""
    shop = Shop.objects.create(club=club, name=name)
    rotation = Rotation.objects.create(
        club=club, name=f"{name} Rotation", open_date=timezone.localdate()
    )
    shop.rotations.add(rotation)
    return shop


def test_create_locked_claim_unlocked(club, player, item, login):
    """Create a character, see it locked, claim, see it unlocked (regular step)."""
    client = login(player)

    # 1. Create character (no template yet) → not locked (nothing to claim)
    create_url = reverse("characters:create", args=[club.slug])
    response = client.post(create_url, {"name": "Test Hero"}, follow=True)
    assert response.status_code == 200

    # Get the created character
    character = Character.objects.get(club=club, name="Test Hero")
    assert character.starting_equipment_claimed is False
    character.level = 1
    character.save()

    # No template active: not locked
    assert inventory_lock_reason(character) == ""
    assert inventory_lock_url(character) == ""

    # 2. Activate a template with a Fighter class entry (coins + one item)
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    template = StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    from starting_equipment.models import StartingEquipmentClassEntry

    StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=fighter,
        min_level=1,
        max_level=20,
        coins_cp=100,
    )

    # Update character with class_option
    character.class_option = fighter
    character.level = 1
    character.save()

    # GET detail: should show lock
    detail_url = reverse("characters:detail", args=[club.slug, character.pk])
    response = client.get(detail_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Inventory locked" in content
    assert "cannot trade yet" in content
    assert "Claim your starting equipment first" in content
    assert "Claim now" in content or "claim" in content.lower()

    # Verify lock reason and URL
    assert (
        inventory_lock_reason(character)
        == "Test Hero cannot trade yet. Claim your starting equipment first."
    )
    assert inventory_lock_url(character) == detail_url

    # Buying should raise InventoryLocked
    from shops.buying import buy
    from shops.models import ShopStock

    shop = _make_open_shop(club)
    stock = ShopStock.objects.create(
        shop=shop, item=item, bundle_units=1, quantity=10, buy_percent=50
    )
    from player_characters.life import InventoryLocked

    with pytest.raises(InventoryLocked):
        buy(character, stock, 1, actor=player)

    # 3. Claim starting equipment (HTMX POST to starting_equipment:claim)
    claim_url = reverse("starting_equipment:claim", args=[club.slug, character.pk])
    response = client.post(claim_url, HTTP_HX_REQUEST="true")
    assert response.status_code == 204  # HTMX success

    # Verify claimed
    character.refresh_from_db()
    assert character.starting_equipment_claimed is True

    # 4. GET detail: no lock, buying works
    response = client.get(detail_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Inventory locked" not in content
    assert "cannot trade yet" not in content

    assert inventory_lock_reason(character) == ""
    assert inventory_lock_url(character) == ""

    # Buy should succeed now
    entry = buy(character, stock, 1, actor=player)
    assert entry.kind == "purchase"
    assert entry.lines.filter(item=item, quantity=1).exists()


def test_create_locked_magic_claim_unlocked(club, player, item, login):
    """Create character with magic template: auto-claims regular,
    locked on magic step → pick → unlocked."""
    client = login(player)

    # Create character (no template yet)
    create_url = reverse("characters:create", args=[club.slug])
    response = client.post(create_url, {"name": "Magic Hero"}, follow=True)
    assert response.status_code == 200

    character = Character.objects.get(club=club, name="Magic Hero")
    character.level = 3
    character.save()

    # Activate a template with Fighter class + magic entitlement
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    template = StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    from starting_equipment.models import StartingEquipmentClassEntry

    StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=fighter,
        min_level=1,
        max_level=20,
        coins_cp=100,
    )
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )

    # Update character with class_option
    character.class_option = fighter
    character.starting_equipment_claimed = True
    character.save()

    # Create a common item for the magic pick (since item fixture is just Rope with no rarity)

    common_item = Item.objects.create(
        club=club, name="Common Sword", value_cp=500, rarity=Rarity.COMMON
    )

    # GET detail: regular step is auto-claimed (nothing to grant or would_grant false),
    # sheet shows magic step lock
    detail_url = reverse("characters:detail", args=[club.slug, character.pk])
    response = client.get(detail_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Inventory locked" in content
    assert "Claim your magic starting items first" in content
    # Magic step URL
    magic_url = reverse("starting_equipment:magic_step", args=[club.slug, character.pk])
    assert magic_url in content

    assert (
        inventory_lock_reason(character)
        == "Magic Hero cannot trade yet. Claim your magic starting items first."
    )
    assert inventory_lock_url(character) == magic_url

    # 2. GET magic_step: creates slots
    response = client.get(magic_url)
    assert response.status_code == 200

    # Verify slot created
    character.refresh_from_db()
    slots = list(character.magic_slots.all())
    assert len(slots) == 1
    assert slots[0].state == MagicStartingSlot.State.OPEN
    assert slots[0].rarity == "common"

    # 3. POST magic_pick with a common item
    common_item = Item.objects.create(
        club=club, name="Common Sword", value_cp=500, rarity=Rarity.COMMON
    )
    pick_url = reverse("starting_equipment:magic_pick", args=[club.slug, character.pk, slots[0].pk])
    response = client.post(pick_url, {"item": str(common_item.pk)}, HTTP_HX_REQUEST="true")
    assert response.status_code == 204

    # 4. GET detail: unlocked
    character.refresh_from_db()
    response = client.get(detail_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Inventory locked" not in content
    assert "cannot trade yet" not in content

    assert inventory_lock_reason(character) == ""
    assert inventory_lock_url(character) == ""

    # Give character coins to buy
    record(character, "award", [Line(coins=100)], actor=player)

    # Buy should succeed
    from shops.buying import buy
    from shops.models import ShopStock

    shop = _make_open_shop(club)
    stock = ShopStock.objects.create(
        shop=shop, item=item, bundle_units=1, quantity=10, buy_percent=50
    )
    entry = buy(character, stock, 1, actor=player)
    assert entry.kind == "purchase"


def test_magic_request_flow(club, player, item, login):
    """Magic request: GET magic_step → POST magic_request → admin approve → unlocked."""
    client = login(player)

    # Create character
    create_url = reverse("characters:create", args=[club.slug])
    response = client.post(create_url, {"name": "Request Hero"}, follow=True)
    assert response.status_code == 200

    character = Character.objects.get(club=club, name="Request Hero")
    character.level = 3
    character.save()

    # Template with Fighter + magic entitlement
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    template = StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    from starting_equipment.models import StartingEquipmentClassEntry

    StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=fighter,
        min_level=1,
        max_level=20,
        coins_cp=100,
    )
    MagicEntitlement.objects.create(
        template=template, min_level=2, max_level=4, rarity="common", count=1
    )

    character.class_option = fighter
    character.starting_equipment_claimed = True
    character.save()

    # GET magic_step: creates slots
    magic_url = reverse("starting_equipment:magic_step", args=[club.slug, character.pk])
    response = client.get(magic_url)
    assert response.status_code == 200

    character.refresh_from_db()
    slots = list(character.magic_slots.all())
    assert len(slots) == 1
    assert slots[0].state == MagicStartingSlot.State.OPEN

    # POST magic_request
    request_url = reverse(
        "starting_equipment:magic_request", args=[club.slug, character.pk, slots[0].pk]
    )
    response = client.post(
        request_url, {"name": "Magic Sword", "description": "A shiny sword"}, HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 204

    # Slot is now REQUESTED - this counts as done (no OPEN slots)
    character.refresh_from_db()
    slots = list(character.magic_slots.all())
    assert slots[0].state == MagicStartingSlot.State.REQUESTED

    # Lock is lifted because REQUESTED means no OPEN slots (magic_claim_done = True)
    assert inventory_lock_reason(character) == ""
    assert inventory_lock_url(character) == ""

    # Admin approve (optional, but slot should already be done)
    from django.contrib.auth import get_user_model

    User = get_user_model()
    admin_user = User.objects.create_superuser(
        "admin@example.com", password="pw", display_name="Admin"
    )
    from accounts.models import Membership

    Membership.objects.create(user=admin_user, club=club, is_club_admin=True)

    # Find the request
    from starting_equipment.models import MagicItemRequest

    request_obj = MagicItemRequest.objects.get(slot=slots[0])

    # Approve via decide_request (requires an item)

    approve_item = Item.objects.create(
        club=club, name="Approved Sword", value_cp=1000, rarity=Rarity.COMMON
    )
    from starting_equipment.magic import decide_request

    decide_request(request_obj, admin_user, approve=True, item=approve_item)

    # Slot is now PICKED
    character.refresh_from_db()
    slots = list(character.magic_slots.all())
    assert slots[0].state == MagicStartingSlot.State.PICKED
    assert magic_claim_done(character) is True

    assert inventory_lock_reason(character) == ""
    assert inventory_lock_url(character) == ""

    # Give character coins to buy
    record(character, "award", [Line(coins=100)], actor=player)

    # Buy should succeed
    from shops.buying import buy
    from shops.models import ShopStock

    shop = _make_open_shop(club)
    stock = ShopStock.objects.create(
        shop=shop, item=item, bundle_units=1, quantity=10, buy_percent=50
    )
    entry = buy(character, stock, 1, actor=player)
    assert entry.kind == "purchase"


def test_admin_mark_done_flow(club, player, club_admin, item, login):
    """Admin mark done: locked character → admin mark → unlocked."""
    client = login(player)

    # Create character with regular claim open
    create_url = reverse("characters:create", args=[club.slug])
    response = client.post(create_url, {"name": "Admin Mark Hero"}, follow=True)
    assert response.status_code == 200

    character = Character.objects.get(club=club, name="Admin Mark Hero")
    character.level = 1
    character.save()

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    template = StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    from starting_equipment.models import StartingEquipmentClassEntry

    StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=fighter,
        min_level=1,
        max_level=20,
        coins_cp=100,
    )

    character.class_option = fighter
    character.save()

    # Locked
    detail_url = reverse("characters:detail", args=[club.slug, character.pk])
    assert inventory_lock_reason(character) != ""
    assert inventory_lock_url(character) == detail_url

    # Admin mark done via function (admin action in Django admin)

    mark_starting_items_done(character, by=club_admin)

    # Unlocked
    character.refresh_from_db()
    assert inventory_lock_reason(character) == ""
    assert inventory_lock_url(character) == ""

    # Give character coins to buy
    record(character, "award", [Line(coins=100)], actor=player)

    # Buy should succeed
    from shops.buying import buy
    from shops.models import ShopStock

    shop = _make_open_shop(club)
    stock = ShopStock.objects.create(
        shop=shop, item=item, bundle_units=1, quantity=10, buy_percent=50
    )
    entry = buy(character, stock, 1, actor=player)
    assert entry.kind == "purchase"


def _make_open_shop(club, name="Test Shop"):
    """Create a shop with an open rotation for today."""
    shop = Shop.objects.create(club=club, name=name)
    rotation = Rotation.objects.create(
        club=club, name=f"{name} Rotation", open_date=timezone.localdate()
    )
    shop.rotations.add(rotation)
    return shop


def test_locked_open_container_modal_title(club, player, login):
    """The locked modal is titled "Inventory locked", not "Container opened"."""
    from items.tests.factories import make_container
    from ledger.services import Line, record

    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    template = StartingEquipmentTemplate.objects.create(club=club, name="Default", is_active=True)
    from starting_equipment.models import StartingEquipmentClassEntry

    StartingEquipmentClassEntry.objects.create(
        template=template, class_option=fighter, min_level=1, max_level=20, coins_cp=100
    )
    client = login(player)
    client.post(reverse("characters:create", args=[club.slug]), {"name": "Locked Hero"})
    character = Character.objects.get(club=club, name="Locked Hero")
    character.class_option = fighter
    character.level = 1
    character.save()
    pack = make_container(club, name="Pack")
    record(character, "award", [Line(item=pack, quantity=1)])
    url = reverse("characters:open_container", args=[club.slug, character.pk, pack.pk])
    html = client.post(url, HTTP_HX_REQUEST="true").content.decode()
    assert "Inventory locked" in html
    assert "Container opened" not in html
