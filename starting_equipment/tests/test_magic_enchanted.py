"""Tests for magic starting slots base-plus-enchantment (story U207-U211)."""

import pytest

from accounts.models import Membership, Message, User
from items.models import Enchantment, Item
from ledger.models import LedgerEntry, LedgerLine
from player_characters.models import Character
from starting_equipment.magic import (
    ItemNotPickable,
    SlotNotOpen,
    decide_request,
    pick_enchanted_for_slot,
    pick_item_for_slot,
    pickable_bases,
    pickable_enchantments,
    pickable_items,
)
from starting_equipment.models import MagicItemRequest, MagicStartingSlot

pytestmark = pytest.mark.story("U207")


def _member(club, email, name, **flags):
    """Create a user with membership in a club."""
    user = User.objects.create_user(email, password="pw", display_name=name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


def _make_enchantment(club, name_pattern, rarity="uncommon", **flags):
    """Create an enchantment."""
    defaults = {
        "name_pattern": name_pattern,
        "rarity": rarity,
        "flat_cp": 100,
        "description": "A test enchantment.",
        "club": club,
    }
    defaults.update(flags)
    return Enchantment.objects.create(**defaults)


def _make_base_item(club, name, rarity="", **flags):
    """Create a plain (non-magic) base item."""
    defaults = {
        "club": club,
        "name": name,
        "value_cp": 500,
        "rarity": rarity,
        "magic_type": "",
        "is_container": False,
    }
    defaults.update(flags)
    return Item.objects.create(**defaults)


def _create_magic_slot(character, rarity="uncommon", position=1, state="requested"):
    """Create a magic slot directly."""
    return MagicStartingSlot.objects.create(
        character=character,
        rarity=rarity,
        position=position,
        state=state,
    )


def _create_request(club, character, slot, name="Test Item", description="Test desc"):
    """Helper to create a pending MagicItemRequest with a message."""
    request = MagicItemRequest.objects.create(
        club=club,
        character=character,
        slot=slot,
        name=name,
        description=description,
        status=MagicItemRequest.Status.PENDING,
    )
    msg = Message.objects.create(
        club=club,
        sender=character.owner,
        character=character,
        body=f"{character.name} requests {name}.",
        kind=Message.Kind.MAGIC_ITEM_REQUEST,
    )
    request.message = msg
    request.save(update_fields=["message"])
    slot.request = request
    slot.save(update_fields=["request"])
    return request


# ---- Fixtures ----


@pytest.fixture
def club_admin_user(club):
    """Club admin user with membership."""
    return _member(club, "ench_admin@example.com", "Ench Admin", is_club_admin=True)


@pytest.fixture
def regular_user(club):
    """Regular player user with membership."""
    return _member(club, "ench_player@example.com", "Ench Player")


@pytest.fixture
def membership(club, player):
    """Membership for the player in the club."""
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def character_with_owner(club, player):
    """Character owned by the player fixture."""
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club, owner=owner, name="Ench Test Char", char_class="Fighter", level=5
    )


@pytest.fixture
def magic_slot(character_with_owner):
    """Create a magic slot for the character (requested state, for decide_request tests)."""
    return _create_magic_slot(
        character_with_owner, rarity="uncommon", position=1, state="requested"
    )


@pytest.fixture
def open_slot(character_with_owner):
    """Create an open magic slot for pick tests."""
    return _create_magic_slot(character_with_owner, rarity="uncommon", position=1, state="open")


# ---- pick_enchanted_for_slot tests ----


@pytest.mark.django_db
def test_pick_enchanted_success(club, character_with_owner, open_slot):
    """Picking base+enchantment creates generated item, ledger entry, picks slot."""
    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon")

    picked = pick_enchanted_for_slot(
        open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
    )

    assert picked.state == MagicStartingSlot.State.PICKED
    assert picked.item is not None
    assert picked.item.base_item == base
    assert picked.item.enchantment == enchantment
    assert picked.item.rarity == "uncommon"

    # Ledger entry
    entry = LedgerEntry.objects.filter(character=character_with_owner, kind="award").first()
    assert entry is not None
    line = LedgerLine.objects.get(entry=entry)
    assert line.item == picked.item
    assert entry.note == "Magic starting item"


@pytest.mark.django_db
def test_pick_enchanted_wrong_rarity(club, character_with_owner, open_slot, make_magic_item):
    """Enchantment rarity must match slot rarity."""
    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="rare")

    with pytest.raises(ItemNotPickable, match="rarity"):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


@pytest.mark.django_db
def test_pick_enchanted_retired_enchantment(club, character_with_owner, open_slot):
    """Retired enchantment is refused."""
    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon", retired=True)

    with pytest.raises(ItemNotPickable, match="retired"):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


@pytest.mark.django_db
def test_pick_enchanted_flagged_enchantment(club, character_with_owner, open_slot):
    """Enchantment flagged no_starting_equipment is refused."""
    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(
        club, "Cloak of {base}", rarity="uncommon", no_starting_equipment=True
    )

    with pytest.raises(ItemNotPickable, match="not allowed"):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


@pytest.mark.django_db
def test_pick_enchanted_retired_base(club, character_with_owner, open_slot):
    """Retired base item is refused."""
    base = _make_base_item(club, "Cloak", rarity="", retired=True)
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon")

    with pytest.raises(ItemNotPickable, match="retired"):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


@pytest.mark.django_db
def test_pick_enchanted_flagged_base(club, character_with_owner, open_slot):
    """Base flagged no_starting_equipment is refused."""
    base = _make_base_item(club, "Cloak", rarity="", no_starting_equipment=True)
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon")

    with pytest.raises(ItemNotPickable, match="not allowed"):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


@pytest.mark.django_db
def test_pick_enchanted_wrong_club(club, other_club, character_with_owner, open_slot):
    """Base and enchantment from different clubs is refused."""
    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(other_club, "Cloak of {base}", rarity="uncommon")

    with pytest.raises(ItemNotPickable, match="different clubs"):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


@pytest.mark.django_db
def test_pick_enchanted_ineligible_base(club, character_with_owner, open_slot):
    """Magic item base (already has rarity) is refused as ineligible."""
    base = _make_base_item(club, "Cloak", rarity="uncommon")  # magic item, not plain base
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon")

    with pytest.raises(ItemNotPickable):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


@pytest.mark.django_db
def test_pick_enchanted_filled_slot_refused(club, character_with_owner, open_slot, make_magic_item):
    """Already-picked slot refuses enchanted pick."""
    # Fill the slot by picking an item first
    existing = make_magic_item(club=club, name="Existing", rarity="uncommon")
    pick_item_for_slot(open_slot, existing, character_with_owner.owner.user)

    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon")

    with pytest.raises(SlotNotOpen):
        pick_enchanted_for_slot(
            open_slot, base, enchantment, choice="", actor=character_with_owner.owner.user
        )


# ---- decide_request with base+enchantment tests ----


@pytest.mark.django_db
def test_decide_request_approve_base_enchantment(
    club, club_admin_user, magic_slot, character_with_owner
):
    """Approve with base+enchantment creates generated item and grants."""
    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon")
    request = _create_request(
        club, character_with_owner, magic_slot, "Cloak of Protection", "Description"
    )

    result = decide_request(
        request,
        club_admin_user,
        approve=True,
        base=base,
        enchantment=enchantment,
        choice="",
    )

    assert result.status == MagicItemRequest.Status.APPROVED

    magic_slot.refresh_from_db()
    assert magic_slot.state == MagicStartingSlot.State.PICKED
    assert magic_slot.item is not None
    assert magic_slot.item.base_item == base
    assert magic_slot.item.enchantment == enchantment

    entry = LedgerEntry.objects.filter(character=character_with_owner, kind="award").first()
    assert entry is not None
    assert entry.note == "Magic starting item"


@pytest.mark.django_db
def test_decide_request_base_and_item_both_refused(
    club, club_admin_user, magic_slot, character_with_owner, make_magic_item
):
    """Providing both item and base+enchantment is refused."""
    base = _make_base_item(club, "Cloak", rarity="")
    enchantment = _make_enchantment(club, "Cloak of {base}", rarity="uncommon")
    item = make_magic_item(club=club, name="Test Item", rarity="uncommon")
    request = _create_request(club, character_with_owner, magic_slot, "Test Item", "Description")

    with pytest.raises(ValueError, match="not both"):
        decide_request(
            request,
            club_admin_user,
            approve=True,
            item=item,
            base=base,
            enchantment=enchantment,
        )


@pytest.mark.django_db
def test_decide_request_neither_item_nor_base_refused(
    club, club_admin_user, magic_slot, character_with_owner
):
    """Providing neither item nor base+enchantment is refused."""
    request = _create_request(club, character_with_owner, magic_slot, "Test Item", "Description")

    with pytest.raises(ValueError, match="requires an item or base"):
        decide_request(request, club_admin_user, approve=True)


@pytest.mark.django_db
def test_decide_request_base_without_enchantment_refused(
    club, club_admin_user, magic_slot, character_with_owner
):
    """Base without enchantment is refused."""
    base = _make_base_item(club, "Cloak", rarity="")
    request = _create_request(club, character_with_owner, magic_slot, "Test Item", "Description")

    with pytest.raises(ValueError, match="Base requires an enchantment"):
        decide_request(request, club_admin_user, approve=True, base=base)


# ---- pickable_items, pickable_enchantments, pickable_bases tests ----


@pytest.mark.django_db
def test_pickable_items_excludes_flagged_generated(club, membership, make_magic_item):
    """pickable_items excludes generated items whose enchantment is flagged or retired."""
    base = _make_base_item(club, "Cloak", rarity="")
    flagged_ench = _make_enchantment(
        club, "Flagged Cloak of {base}", rarity="uncommon", no_starting_equipment=True
    )
    retired_ench = _make_enchantment(
        club, "Retired Cloak of {base}", rarity="uncommon", retired=True
    )
    ok_ench = _make_enchantment(club, "OK Cloak of {base}", rarity="uncommon")

    # Create generated items
    Item.objects.create(
        club=club,
        name="Flagged Cloak",
        base_item=base,
        enchantment=flagged_ench,
        rarity="uncommon",
        retired=False,
        no_starting_equipment=True,
    )
    Item.objects.create(
        club=club,
        name="Retired Cloak",
        base_item=base,
        enchantment=retired_ench,
        rarity="uncommon",
        retired=True,
        no_starting_equipment=False,
    )
    ok_item = Item.objects.create(
        club=club,
        name="OK Cloak",
        base_item=base,
        enchantment=ok_ench,
        rarity="uncommon",
        retired=False,
        no_starting_equipment=False,
    )

    items = pickable_items(club, membership, "uncommon", "")
    item_names = {i.name for i in items}

    assert "Flagged Cloak" not in item_names
    assert "Retired Cloak" not in item_names
    assert ok_item.name in item_names


@pytest.mark.django_db
def test_pickable_enchantments_returns_active_unflagged(club, membership):
    """pickable_enchantments returns active, non-flagged enchantments of slot rarity."""
    _make_enchantment(club, "Cloak of {base}", rarity="uncommon")
    _make_enchantment(club, "Ring of {base}", rarity="uncommon")
    _make_enchantment(club, "Rare Cloak of {base}", rarity="rare")
    _make_enchantment(club, "Retired Cloak of {base}", rarity="uncommon", retired=True)
    _make_enchantment(
        club, "Flagged Cloak of {base}", rarity="uncommon", no_starting_equipment=True
    )

    results = pickable_enchantments(club, "uncommon")
    names = {e.name_pattern for e in results}

    assert "Cloak of {base}" in names
    assert "Ring of {base}" in names
    assert "Rare Cloak of {base}" not in names  # wrong rarity
    assert "Retired Cloak of {base}" not in names  # retired
    assert "Flagged Cloak of {base}" not in names  # flagged


@pytest.mark.django_db
def test_pickable_bases_returns_eligible(club, membership):
    """pickable_bases returns eligible bases for an enchantment."""
    _make_base_item(club, "Cloak", rarity="")
    _make_base_item(club, "Robe", rarity="")
    _make_base_item(club, "Magic Wand", rarity="uncommon")  # magic item, not eligible

    enchantment = _make_enchantment(club, "{base} of Protection", rarity="uncommon")

    results = pickable_bases(club, enchantment)
    names = {b.name for b in results}

    assert "Cloak" in names
    assert "Robe" in names
    assert "Magic Wand" not in names  # magic item, not eligible as base


@pytest.mark.django_db
def test_pickable_bases_excludes_flagged(club, membership):
    """pickable_bases excludes bases flagged no_starting_equipment."""
    _make_base_item(club, "Cloak", rarity="")
    _make_base_item(club, "Robe", rarity="", no_starting_equipment=True)

    enchantment = _make_enchantment(club, "{base} of Protection", rarity="uncommon")

    results = pickable_bases(club, enchantment)
    names = {b.name for b in results}

    assert "Cloak" in names
    assert "Robe" not in names  # flagged


# ---- items:create base plus enchantment path ----


def _post_enchanted(client, club, data, **extra):
    from django.urls import reverse

    return client.post(reverse("items:create", kwargs={"club_slug": club.slug}), data, **extra)


@pytest.mark.story("U210")
@pytest.mark.django_db
def test_create_view_grants_base_plus_enchantment(
    client, club, club_admin_user, character_with_owner, magic_slot
):
    base = _make_base_item(club, "Cloak")
    enchantment = _make_enchantment(club, "Cloak of {base}")
    req = _create_request(club, character_with_owner, magic_slot)
    client.force_login(club_admin_user)

    resp = _post_enchanted(
        client,
        club,
        {"base": base.pk, "enchantment": enchantment.pk, "magic_request": req.pk},
    )

    assert resp.status_code == 302
    from django.urls import reverse

    assert resp.url == reverse("accounts:message_inbox", kwargs={"club_slug": club.slug})
    req.refresh_from_db()
    assert req.status == MagicItemRequest.Status.APPROVED
    texts = [str(m) for m in resp.wsgi_request._messages]
    assert f"Granted Cloak + Cloak of {{base}} to {character_with_owner.name}." in texts


@pytest.mark.story("U210")
@pytest.mark.django_db
def test_create_view_enchanted_htmx_trigger(
    client, club, club_admin_user, character_with_owner, magic_slot
):
    base = _make_base_item(club, "Cloak")
    enchantment = _make_enchantment(club, "Cloak of {base}")
    req = _create_request(club, character_with_owner, magic_slot)
    client.force_login(club_admin_user)

    resp = _post_enchanted(
        client,
        club,
        {"base": base.pk, "enchantment": enchantment.pk, "magic_request": req.pk},
        HTTP_HX_REQUEST="true",
    )

    trigger = resp["HX-Trigger"]
    assert "appModalClose" in trigger
    assert "inboxChanged" in trigger
    assert "itemCreated" in trigger


@pytest.mark.story("U210")
@pytest.mark.django_db
def test_create_view_enchanted_unknown_base_rerenders(
    client, club, club_admin_user, character_with_owner, magic_slot
):
    enchantment = _make_enchantment(club, "Cloak of {base}")
    req = _create_request(club, character_with_owner, magic_slot)
    client.force_login(club_admin_user)

    resp = _post_enchanted(
        client,
        club,
        {"base": 999999, "enchantment": enchantment.pk, "magic_request": req.pk},
    )

    assert resp.status_code == 200
    assert resp.context["error"] == "Base item not found."
    req.refresh_from_db()
    assert req.status == MagicItemRequest.Status.PENDING
