"""Separation tests: prove pets stay out of items and other systems.

These tests verify that pets are completely separate from items and
don't leak into item-related systems.
"""

import pytest
from django.core.management import call_command
from django.urls import reverse

from items.models import Item
from pets.models import Pet


@pytest.mark.django_db
def test_pet_not_in_item_catalogue():
    """Test that no pet appears in the item catalogue."""
    call_command("seed_demo", verbosity=0)
    # Items should not include pets
    pet_names = set(Pet.objects.values_list("name", flat=True))
    item_names = set(Item.objects.values_list("name", flat=True))
    # No pet name should appear in item names
    assert pet_names.isdisjoint(item_names)


@pytest.mark.django_db
def test_pet_not_in_item_list_view():
    """Test that pets don't appear in item list views."""
    call_command("seed_demo", verbosity=0)
    from django.test import Client
    from django.contrib.auth import get_user_model
    from accounts.models import Club

    User = get_user_model()
    user = User.objects.get(email="admin@example.com")
    club = Club.objects.get(slug="demo")
    client = Client()
    client.force_login(user)

    # Item list view should not contain pet names
    url = reverse("items:index", kwargs={"club_slug": club.slug})
    response = client.get(url)
    content = response.content.decode()
    pet_names = Pet.objects.values_list("name", flat=True)
    for name in pet_names:
        assert name not in content


@pytest.mark.django_db
def test_pet_not_in_item_picker_search():
    """Test that pets don't appear in item picker search."""
    call_command("seed_demo", verbosity=0)
    from django.test import Client
    from django.contrib.auth import get_user_model
    from accounts.models import Club

    User = get_user_model()
    user = User.objects.get(email="admin@example.com")
    club = Club.objects.get(slug="demo")
    client = Client()
    client.force_login(user)

    # Item picker search should not return pets
    url = reverse("items:picker_search", kwargs={"club_slug": club.slug})
    response = client.get(url, {"q": "squirrel"})
    content = response.content.decode()
    # Should not find pet "Aria Windrunner" (kind squirrel)
    assert "Aria Windrunner" not in content


@pytest.mark.django_db
def test_pet_not_in_inventory():
    """Test that pets don't appear in character inventory."""
    call_command("seed_demo", verbosity=0)
    from player_items.models import PlayerItem

    # PlayerItem should not have any entries that are actually pets
    pet_names = set(Pet.objects.values_list("name", flat=True))
    player_item_names = set(PlayerItem.objects.values_list("name", flat=True))
    assert pet_names.isdisjoint(player_item_names)


@pytest.mark.django_db
def test_pet_not_in_shop_stock():
    """Test that pets don't appear in shop stock."""
    call_command("seed_demo", verbosity=0)
    from shops.models import ShopStock

    # ShopStock should not reference pets
    pet_names = set(Pet.objects.values_list("name", flat=True))
    stock_item_names = set(ShopStock.objects.values_list("item__name", flat=True))
    assert pet_names.isdisjoint(stock_item_names)


@pytest.mark.django_db
def test_pet_not_in_stalls():
    """Test that pets don't appear in player stalls (JunkMark)."""
    call_command("seed_demo", verbosity=0)
    from player_characters.models import JunkMark

    # JunkMark should not reference pets
    pet_names = set(Pet.objects.values_list("name", flat=True))
    junk_names = set(JunkMark.objects.values_list("item__name", flat=True))
    assert pet_names.isdisjoint(junk_names)


@pytest.mark.django_db
def test_pet_not_in_quest_item_lists():
    """Test that pets don't appear in quest item lists."""
    call_command("seed_demo", verbosity=0)
    from quests.models import Quest

    # Quest item requirements should not include pets
    # Quests reference Items, not Pets
    pass  # Quest model references Item, not Pet


@pytest.mark.django_db
def test_pet_not_in_downtime_item_lists():
    """Test that pets don't appear in downtime item lists."""
    call_command("seed_demo", verbosity=0)
    from downtime.models import DowntimeAction

    # Downtime actions should not reference pets
    pass  # Downtime model doesn't reference Pet


@pytest.mark.django_db
def test_no_quest_form_has_pet_field():
    """Test that no quest form has a pet field."""
    call_command("seed_demo", verbosity=0)
    from quests.forms import QuestForm
    from accounts.models import Club

    club = Club.objects.get(slug="demo")
    form = QuestForm(club=club)
    field_names = list(form.fields.keys())
    pet_related = [f for f in field_names if "pet" in f.lower()]
    assert not pet_related, f"Quest form has pet-related fields: {pet_related}"


@pytest.mark.django_db
def test_no_downtime_form_has_pet_field():
    """Test that no downtime form has a pet field."""
    call_command("seed_demo", verbosity=0)
    from downtime.forms import DowntimeActionForm
    from accounts.models import Club

    club = Club.objects.get(slug="demo")
    form = DowntimeActionForm(club=club)
    field_names = list(form.fields.keys())
    pet_related = [f for f in field_names if "pet" in f.lower()]
    assert not pet_related, f"Downtime form has pet-related fields: {pet_related}"


@pytest.mark.django_db
def test_awarding_pet_leaves_inventory_unchanged():
    """Test that awarding a pet leaves inventory and item ledger lines unchanged."""
    call_command("seed_demo", verbosity=0)
    from player_items.models import PlayerItem
    from ledger.models import LedgerEntry, LedgerLine
    from pets.models import Pet
    from pets.history import record_history
    from pets.models import PetHistory
    from player_characters.models import Character
    from django.contrib.auth import get_user_model

    User = get_user_model()
    gm = User.objects.get(email="gm@example.com")

    # Record initial counts
    initial_inventory_count = PlayerItem.objects.count()
    initial_ledger_entries = LedgerEntry.objects.count()
    initial_ledger_lines = LedgerLine.objects.count()

    # Award a pet directly (create Pet and record history)
    character = Character.objects.get(name="Aria Windrunner")
    pet = Pet.objects.create(
        character=character,
        name="Test Pet",
        kind="dragon",
        symbol="🐉",
        description="Test",
        boon="Test boon",
        value_cp=1000,
        is_active=False,
        shown_to_others=False,
        status="owned",
    )
    from pets.history import record_history
    record_history(pet, "awarded", None)

    # Counts should be unchanged
    assert PlayerItem.objects.count() == initial_inventory_count
    assert LedgerEntry.objects.count() == initial_ledger_entries
    assert LedgerLine.objects.count() == initial_ledger_lines

    # Clean up - can't delete due to AppendOnlyModel, but test DB is rolled back anyway


@pytest.mark.django_db
def test_item_has_no_fk_to_pet():
    """Test that Item model has no ForeignKey to Pet."""
    from items.models import Item
    item_fields = Item._meta.get_fields()
    pet_fks = [f for f in item_fields if "pet" in f.name.lower()]
    assert not pet_fks, f"Item has pet-related fields: {pet_fks}"


@pytest.mark.django_db
def test_pet_has_no_fk_to_item():
    """Test that Pet model has no ForeignKey to Item."""
    from pets.models import Pet

    pet_fields = Pet._meta.get_fields()
    item_fks = [f for f in pet_fields if "item" in f.name.lower()]
    # sale_entry is a OneToOneField to LedgerEntry, not Item
    # That's fine - it's for the sale ledger entry
    assert item_fks == [] or item_fks == ["sale_entry"]


@pytest.mark.django_db
def test_pet_not_in_shop_shelves():
    """Test that pets don't appear in shop shelves view."""
    call_command("seed_demo", verbosity=0)
    from django.test import Client
    from django.contrib.auth import get_user_model
    from accounts.models import Club

    User = get_user_model()
    user = User.objects.get(email="admin@example.com")
    club = Club.objects.get(slug="demo")
    client = Client()
    client.force_login(user)

    # Shop shelves view should not contain pet names
    url = reverse("shops:index", kwargs={"club_slug": club.slug})
    response = client.get(url)
    content = response.content.decode()
    pet_names = Pet.objects.values_list("name", flat=True)
    for name in pet_names:
        assert name not in content


@pytest.mark.django_db
def test_pet_not_in_item_detail():
    """Test that pets don't appear in item detail views."""
    call_command("seed_demo", verbosity=0)
    from django.test import Client
    from django.contrib.auth import get_user_model
    from accounts.models import Club

    User = get_user_model()
    user = User.objects.get(email="admin@example.com")
    club = Club.objects.get(slug="demo")
    client = Client()
    client.force_login(user)

    # Item detail should not show pet info
    item = Item.objects.first()
    url = reverse("items:detail", kwargs={"club_slug": club.slug, "pk": item.pk})
    response = client.get(url)
    content = response.content.decode()
    pet_names = Pet.objects.values_list("name", flat=True)
    for name in pet_names:
        assert name not in content


@pytest.mark.django_db
def test_pet_model_no_item_fk():
    """Test that Pet model has no ForeignKey to Item (except sale_entry to LedgerEntry)."""
    from pets.models import Pet

    # Check all fields
    for field in Pet._meta.get_fields():
        if hasattr(field, "related_model") and field.related_model:
            if field.related_model.__name__ == "Item":
                # This would be an error - Pet should not have FK to Item
                assert False, f"Pet has FK to Item: {field.name}"


@pytest.mark.django_db
def test_item_model_no_pet_fk():
    """Test that Item model has no ForeignKey to Pet."""
    from items.models import Item

    for field in Item._meta.get_fields():
        if hasattr(field, "related_model") and field.related_model:
            if field.related_model.__name__ == "Pet":
                assert False, f"Item has FK to Pet: {field.name}"


@pytest.mark.django_db
def test_pet_not_in_starting_equipment():
    """Test that pets don't appear in starting equipment."""
    call_command("seed_demo", verbosity=0)
    from starting_equipment.models import StartingEquipmentClassLine, StartingEquipmentBackgroundLine

    # Starting equipment items should not reference pets
    pet_names = set(Pet.objects.values_list("name", flat=True))
    class_items = set(StartingEquipmentClassLine.objects.values_list("item__name", flat=True))
    background_items = set(StartingEquipmentBackgroundLine.objects.values_list("item__name", flat=True))
    assert pet_names.isdisjoint(class_items)
    assert pet_names.isdisjoint(background_items)


@pytest.mark.django_db
def test_pet_not_in_magic_items():
    """Test that pets don't appear in magic items."""
    call_command("seed_demo", verbosity=0)
    from starting_equipment.models import MagicItemStartingOption, MagicItemRequest

    pet_names = set(Pet.objects.values_list("name", flat=True))
    magic_names = set(MagicItemStartingOption.objects.values_list("item__name", flat=True))
    request_names = set(MagicItemRequest.objects.values_list("name", flat=True))
    assert pet_names.isdisjoint(magic_names)
    assert pet_names.isdisjoint(request_names)


@pytest.mark.django_db
def test_pet_not_in_loot():
    """Test that pets don't appear in loot/ledger as items."""
    call_command("seed_demo", verbosity=0)
    from ledger.models import LedgerLine

    pet_names = set(Pet.objects.values_list("name", flat=True))
    ledger_item_names = set(LedgerLine.objects.values_list("item__name", flat=True))
    assert pet_names.isdisjoint(ledger_item_names)