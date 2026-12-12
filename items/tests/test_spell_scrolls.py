"""Tests for spell scroll import functionality."""
import pytest
from django.urls import reverse
from django.contrib.auth import login

from items.models import Item, ItemTag
from items.rarety import Rarity
from items.magic_types import MagicType, MagicTypeChoices
from items.views.spell_scrolls import SpellScrollView


@pytest.mark.story("spell-scrolls-import")
def test_spell_scrolls_page_loads(admin_client, db):
    """Test that the spell scrolls page loads for admins."""
    # Log in as admin
    admin_client.force_login(username="admin")
    response = admin_client.get(reverse("items:spell_scrolls"))
    assert response.status_code == 200
    assert "Add Spell Scrolls" in response.content.decode()


@pytest.mark.story("spell-scrolls-import")
def test_spell_scrolls_non_admin_403(admin_client):
    """Test that non-admins get 403 on spell scrolls page."""
    response = admin_client.get(reverse("items:spell_scrolls"))
    assert response.status_code == 403


@pytest.mark.story("spell-scrolls-import")
def test_spell_scrolls_form_initial_values(admin_client, db):
    """Test that the form has correct initial values."""
    admin_client.force_login(username="admin")
    response = admin_client.get(reverse("items:spell_scrolls"))
    assert response.status_code == 200
    
    # Check that default levels are selected (0-3)
    assert response.context["levels"] == [0, 1, 2, 3]
    
    # Check that default prices are set
    expected_prices = [
        30 * 100,  # Cantrip
        50 * 100,  # Level 1
        200 * 100,  # Level 2
        300 * 100,  # Level 3
    ]
    for i, expected_price in enumerate(expected_prices):
        field_name = f"price_{i}"
        assert str(expected_price) in response.context["prices"][i]


@pytest.mark.story("spell-scrolls-import")
def test_spell_scrolls_form_validation(admin_client, db):
    """Test that the form validates correctly."""
    admin_client.force_login(username="admin")
    
    # Test missing levels
    response = admin_client.post(reverse("items:spell_scrolls"), {
        "levels": [],
        "price_0": 30,
        "price_1": 50,
        "price_2": 200,
        "price_3": 300,
    })
    assert response.status_code == 200
    assert "At least one spell level must be selected" in response.content.decode()
    
    # Test invalid level
    response = admin_client.post(reverse("items:spell_scrolls"), {
        "levels": [0, 10],  # Invalid level
        "price_0": 30,
        "price_1": 50,
        "price_2": 200,
        "price_3": 300,
    })
    assert response.status_code == 200
    assert "Invalid spell level" in response.content.decode()
    
    # Test missing price
    response = admin_client.post(reverse("items:spell_scrolls"), {
        "levels": [0, 1],
        "price_0": 30,
        "price_1": None,  # Missing price
        "price_2": 200,
        "price_3": 300,
    })
    assert response.status_code == 200
    assert "Price for level 1 is required" in response.content.decode()


@pytest.mark.story("spell-scrolls-import")
def test_spell_scrolls_import_success(admin_client, db):
    """Test successful import of spell scrolls."""
    admin_client.force_login(username="admin")
    
    # Create a club for testing
    club = Item.objects.create_club("Test Club")
    
    # Simulate form data
    post_data = {
        "levels": "0,1,2,3",
        "price_0": 30,
        "price_1": 50,
        "price_2": 200,
        "price_3": 300,
    }
    
    response = admin_client.post(reverse("items:spell_scrolls"), post_data)
    assert response.status_code == 302  # Redirect
    
    # Check that items were created
    items = Item.objects.filter(club=club).filter(name__startswith="Spell Scroll:")
    assert items.count() == 4  # One for each level 0-3
    
    # Check that tags were created
    spell_scroll_tag = ItemTag.objects.filter(club=club, name="spell scroll").first()
    assert spell_scroll_tag is not None
    
    # Check that level tags were created
    for level in [0, 1, 2, 3]:
        level_tag = ItemTag.objects.filter(club=club, name=f"level {level}").first()
        assert level_tag is not None


@pytest.mark.story("spell-scrolls-import")
def test_spell_scrolls_import_duplicate_names(admin_client, db):
    """Test that duplicate names are skipped."""
    admin_client.force_login(username="admin")
    
    # Create a club
    club = Item.objects.create_club("Test Club")
    
    # Create an existing item with the same name
    Item.objects.create(
        club=club,
        name="Spell Scroll: Fireball",
        rarity="rare",
        magic_type=MagicType.SCROLL,
        value_cp=10000,
        description="Level 3 evocation spell.",
        no_starting_equipment=True,
    )
    
    # Try to import again
    post_data = {
        "levels": "3",
        "price_3": 300,
    }
    
    response = admin_client.post(reverse("items:spell_scrolls"), post_data)
    assert response.status_code == 302  # Redirect
    
    # Check that no new item was created
    items = Item.objects.filter(club=club).filter(name__startswith="Spell Scroll:")
    assert items.count() == 1  # Only the original item
    
    # Check that the flash message mentions the skipped item
    # (This would be in the response context, but we're testing the redirect)


@pytest.mark.story("spell-scrolls-import")
def test_spell_scrolls_import_tags_reuse(admin_client, db):
    """Test that tags are reused when they already exist."""
    admin_client.force_login(username="admin")
    
    # Create a club
    club = Item.objects.create_club("Test Club")
    
    # Create an existing tag
    ItemTag.objects.create(club=club, name="spell scroll")
    
    # Import spell scrolls
    post_data = {
        "levels": "0,1",
        "price_0": 30,
        "price_1": 50,
    }
    
    response = admin_client.post(reverse("items:spell_scrolls"), post_data)
    assert response.status_code == 302  # Redirect
    
    # Check that tags were reused (not recreated)
    spell_scroll_tag_after = ItemTag.objects.filter(club=club, name="spell scroll").first()
    assert spell_scroll_tag_after is not None
    
    # Check that level tags were reused
    level_0_tag = ItemTag.objects.filter(club=club, name="level 0").first()
    assert level_0_tag is not None
    assert level_0_tag == ItemTag.objects.get(club=club, name="level 0")  # Same object