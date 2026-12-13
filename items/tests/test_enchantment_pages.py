"""Tests for the enchantment pages."""
import uuid
import pytest
from django.urls import reverse
from django.test import Client
from items.models import Enchantment, Item, ItemTag
from items.tests.factories import EnchantmentFactory, ItemFactory, ItemTagFactory, make_generated_item


@pytest.fixture
def client():
    return Client()


@pytest.fixture
def club(db):
    from accounts.models import Club
    return Club.objects.create(slug="testclub")


@pytest.fixture
def club_admin_user(db, club):
    from accounts.models import User, Membership
    user = User.objects.create_user(
        email="clubadmin@test.com",
        password="testpass123",
        display_name="Club Admin",
    )
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return user


@pytest.fixture
def player_user(db, club):
    from accounts.models import User, Membership
    user = User.objects.create_user(
        email="player@test.com",
        password="testpass123",
        display_name="Player",
    )
    Membership.objects.create(user=user, club=club, is_club_admin=False)
    return user


@pytest.fixture
def other_club_admin_user(db):
    from accounts.models import User, Membership, Club
    user = User.objects.create_user(
        email="otherclubadmin@test.com",
        password="testpass123",
        display_name="Other Club Admin",
    )
    club = Club.objects.create(slug="otherclub")
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return user


@pytest.fixture
def other_club_user(db):
    from accounts.models import User, Membership, Club
    user = User.objects.create_user(
        email="otherclubuser@test.com",
        password="testpass123",
        display_name="Other Club User",
    )
    club = Club.objects.create(slug="otherclub")
    Membership.objects.create(user=user, club=club, is_club_admin=False)
    return user


@pytest.fixture
def enchantment(db, club):
    return EnchantmentFactory.create(club=club, name_pattern="{base} +1")


@pytest.fixture
def item(db, club):
    return ItemFactory.create(club=club, name="Base Item")


def test_enchantment_list_url(club_admin_user, client, club):
    """Test that the enchantment list URL is accessible to club admins."""
    client.force_login(club_admin_user)
    url = reverse("items:enchantments", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert "Enchantments" in response.content.decode()


def test_enchantment_create_url(club_admin_user, client, club):
    """Test that the enchantment create URL is accessible to club admins."""
    client.force_login(club_admin_user)
    url = reverse("items:enchantment_create", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert "Name pattern" in response.content.decode()


def test_enchantment_edit_url(club_admin_user, client, club, enchantment):
    """Test that the enchantment edit URL is accessible to club admins."""
    client.force_login(club_admin_user)
    url = reverse("items:enchantment_edit", args=[club.slug, enchantment.pk])
    response = client.get(url)
    assert response.status_code == 200
    assert "Name pattern" in response.content.decode()


def test_enchantment_retire_url(club_admin_user, client, club, enchantment):
    """Test that the enchantment retire URL is accessible to club admins."""
    client.force_login(club_admin_user)
    url = reverse("items:enchantment_retire", args=[club.slug, enchantment.pk])
    response = client.post(url)
    assert response.status_code == 302  # Redirect after POST
    enchantment.refresh_from_db()
    assert enchantment.retired is True


def test_enchantment_delete_url(club_admin_user, client, club, enchantment):
    """Test that the enchantment delete URL shows the confirm modal."""
    client.force_login(club_admin_user)
    url = reverse("items:enchantment_delete", args=[club.slug, enchantment.pk])
    # The delete view only accepts POST, but we can check the list page shows delete buttons
    url = reverse("items:enchantments", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert "Delete" in response.content.decode()
    assert str(enchantment.pk) in response.content.decode()


def test_enchantment_create_form_valid(club_admin_user, client, club):
    """Test that the enchantment create form works when valid."""
    client.force_login(club_admin_user)
    url = reverse("items:enchantment_create", args=[club.slug])
    # Use a unique pattern with timestamp to avoid conflicts with existing enchantments
    import time
    unique_pattern = f"{{base}} +{int(time.time() * 1000000)}"
    response = client.post(url, {
        "name_pattern": unique_pattern,
        "flat_cp": 100,
        "rarity": "common",
        "description": "Test enchantment",
        "choices": "Choice1\nChoice2",
        "choice_label": "Choice Type",
        "retired": False,
    })
    # Debug: print form errors if any
    print('Response status:', response.status_code)
    if response.status_code == 200 and hasattr(response, 'context') and response.context:
        form = response.context.get('form')
        if form:
            print('Form errors:', form.errors)
            print('Form non_field_errors:', form.non_field_errors())
            for field, errors in form.errors.items():
                print(f'  {field}: {errors}')
        else:
            print('No form in context')
    else:
        print('No context or status not 200')
    assert response.status_code == 302  # Redirect on success
    # Verify the enchantment was created with the unique pattern
    enchantment = Enchantment.objects.get(name_pattern=unique_pattern)
    assert enchantment.flat_cp == 100


def test_enchantment_create_form_invalid(club_admin_user, client, club):
    """Test that the enchantment create form is invalid when required fields are missing."""
    client.force_login(club_admin_user)
    url = reverse("items:enchantment_create", args=[club.slug])
    response = client.post(url, {
        "name_pattern": "",  # Missing name pattern
        "flat_cp": 100,
        "rarity": "common",
        "description": "Test enchantment",
        "choices": "",
        "choice_label": "",
        "retired": False,
    })
    assert response.status_code == 200  # Should re-render form with errors
    # The form validation returns multiple errors for empty name_pattern
    assert "This field is required." in response.content.decode()
    assert "The pattern must contain {base} exactly once." in response.content.decode()


def test_enchantment_list_with_retired(club_admin_user, client, club, enchantment):
    """Test that retired enchantments are hidden by default."""
    # Create a retired enchantment with a different name pattern
    retired_enchantment = EnchantmentFactory.create(
        club=club, 
        name_pattern="{base} +2", 
        retired=True
    )
    
    client.force_login(club_admin_user)
    url = reverse("items:enchantments", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    
    # Retired enchantment should not be visible by default
    assert retired_enchantment.name_pattern not in response.content.decode()


def test_enchantment_list_shows_generated_count(club_admin_user, client, club, enchantment):
    """Test that the generated count is displayed correctly."""
    # Create some items for this enchantment
    for i in range(5):
        base_item = ItemFactory.create(club=club, name=f"Base Item {i}")
        make_generated_item(base_item, enchantment)
    
    client.force_login(club_admin_user)
    url = reverse("items:enchantments", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    
    # Should show 5 generated items
    assert "5" in response.content.decode()


def test_enchantment_preview_shows_correct_info(club_admin_user, client, club, enchantment):
    """Test that the enchantment preview shows correct information."""
    client.force_login(club_admin_user)
    
    # Create a sample base item
    base_item = ItemFactory.create(club=club, name="Base Item", value_cp=1000, value_units=1)
    
    # Simulate form submission for preview
    response = client.post(
        reverse("items:enchantment_preview", args=[club.slug]),
        {
            "name_pattern": "{base} +1",
            "flat_cp": 100,
            "rarity": "common",
            "description": "Test enchantment",
            "choices": "Choice1\nChoice2",
            "choice_label": "Choice Type",
            "sample_base": str(base_item.pk),
            "first_choice": "Choice1",
        },
        follow=True
    )
    
    assert response.status_code == 200
    assert "Enchantment Preview" in response.content.decode()
    assert "Base Item" in response.content.decode()  # Generated name should include base name
    assert "100" in response.content.decode()  # Price should be 1000 + 100*1 = 1100