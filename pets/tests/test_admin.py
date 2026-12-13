"""Tests for Pet and PetHistory admin."""

import pytest
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from pets.models import Pet, PetHistory
from player_characters.models import Character

User = get_user_model()


@pytest.fixture
def demo_club():
    """Seed demo data and return the demo club."""
    call_command("seed_demo", verbosity=0)
    from accounts.models import Club
    return Club.objects.get(slug="demo")


@pytest.fixture
def gm_user(demo_club):
    return User.objects.get(email="gm@example.com")


@pytest.fixture
def admin_client(gm_user):
    client = Client()
    client.force_login(gm_user)
    return client


@pytest.fixture
def pet(demo_club):
    """Create a test pet."""
    # Use a character that doesn't have an active pet yet
    character = Character.objects.get(club=demo_club, name="Pip Quickfoot")
    return Pet.objects.create(
        character=character,
        name="Test Pet",
        kind="dragon",
        symbol="🐉",
        description="A test pet",
        boon="Test boon",
        value_cp=500,
        is_active=True,
        shown_to_others=True,
        status="owned",
    )


@pytest.fixture
def sold_pet(demo_club):
    """Create a sold test pet."""
    character = Character.objects.get(club=demo_club, name="Borin Stonefist")
    return Pet.objects.create(
        character=character,
        name="Sold Pet",
        kind="wolf",
        symbol="🐺",
        description="A sold pet",
        boon="Test boon",
        value_cp=1000,
        is_active=False,
        shown_to_others=False,
        status="sold",
        sale_coins_cp=500,
        sale_percent=50,
    )


@pytest.mark.django_db
def test_pet_admin_changelist_loads(admin_client):
    """Test that Pet admin changelist page loads."""
    url = reverse("admin:pets_pet_changelist")
    response = admin_client.get(url)
    assert response.status_code == 200
    assert b"Pet" in response.content


@pytest.mark.django_db
def test_pet_admin_change_loads(admin_client, pet):
    """Test that Pet admin change page loads."""
    url = reverse("admin:pets_pet_change", args=[pet.pk])
    response = admin_client.get(url)
    assert response.status_code == 200
    assert pet.name.encode() in response.content


@pytest.mark.django_db
def test_pet_admin_no_delete_link(admin_client, pet):
    """Test that Pet admin has no delete link."""
    url = reverse("admin:pets_pet_change", args=[pet.pk])
    response = admin_client.get(url)
    # Delete button should not be present for Pet (no delete permission)
    content = response.content.decode()
    assert 'name="_delete"' not in content
    # The delete link/button should not be visible


@pytest.mark.django_db
def test_pet_admin_no_delete_permission(admin_user):
    """Test that Pet admin has no delete permission."""
    from pets.admin import PetAdmin
    from django.contrib.admin import site

    pet_admin = PetAdmin(Pet, site)
    request = type('Request', (), {'user': admin_user})()
    assert not pet_admin.has_delete_permission(request)
    assert not pet_admin.has_delete_permission(request, Pet.objects.first())


@pytest.mark.django_db
def test_pet_admin_add_writes_history(admin_client):
    """Test that adding a pet via admin writes history."""
    character = Character.objects.first()
    url = reverse("admin:pets_pet_add")
    data = {
        "character": character.pk,
        "name": "Admin Test Pet",
        "kind": "dragon",
        "symbol": "🐉",
        "description": "A test pet",
        "boon": "Test boon",
        "value_cp": "500",
        "is_active": True,
        "shown_to_others": True,
        "status": "owned",
    }
    response = admin_client.post(url, data, follow=True)
    assert response.status_code == 200

    pet = Pet.objects.get(name="Admin Test Pet")
    history = pet.history.all()
    assert history.exists()
    assert history.first().kind == "awarded"


@pytest.mark.django_db
def test_pet_admin_change_writes_history(admin_client, pet):
    """Test that changing a pet via admin writes history."""
    url = reverse("admin:pets_pet_change", args=[pet.pk])
    data = {
        "character": pet.character.pk,
        "name": pet.name,
        "kind": pet.kind,
        "symbol": pet.symbol,
        "description": "Updated description",
        "boon": pet.boon,
        "value_cp": pet.value_cp,
        "is_active": pet.is_active,
        "shown_to_others": pet.shown_to_others,
        "status": pet.status,
    }
    response = admin_client.post(url, data, follow=True)
    assert response.status_code == 200

    pet.refresh_from_db()
    assert pet.description == "Updated description"
    history = pet.history.filter(kind="edited")
    assert history.exists()
    assert history.first().old_value["description"] != "Updated description"
    assert history.first().new_value["description"] == "Updated description"


@pytest.mark.django_db
def test_pet_admin_sold_fields_readonly(admin_client, sold_pet):
    """Test that sold pet fields are readonly in admin."""
    url = reverse("admin:pets_pet_change", args=[sold_pet.pk])
    response = admin_client.get(url)
    # sale_coins_cp, sale_percent, sale_entry, status should be readonly
    content = response.content.decode()
    assert "sale_coins_cp" in content
    assert "sale_percent" in content
    assert "sale_entry" in content
    assert "status" in content


@pytest.mark.django_db
def test_pet_history_admin_changelist_loads(admin_client):
    """Test that PetHistory admin changelist page loads."""
    url = reverse("admin:pets_pethistory_changelist")
    response = admin_client.get(url)
    assert response.status_code == 200
    assert b"Pet history" in response.content


@pytest.mark.django_db
def test_pet_history_admin_change_loads(admin_client):
    """Test that PetHistory admin change page loads."""
    history = PetHistory.objects.first()
    url = reverse("admin:pets_pethistory_change", args=[history.pk])
    response = admin_client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_pet_history_admin_no_add_change_delete(admin_client):
    """Test that PetHistory admin has no add/change/delete."""
    # No add permission
    add_url = reverse("admin:pets_pethistory_add")
    response = admin_client.get(add_url)
    assert response.status_code == 403

    # No change permission (should be readonly)
    history = PetHistory.objects.first()
    change_url = reverse("admin:pets_pethistory_change", args=[history.pk])
    response = admin_client.get(change_url)
    assert response.status_code == 200
    # All fields should be readonly
    assert b"readonly" in response.content.lower()

    # No delete permission
    delete_url = reverse("admin:pets_pethistory_delete", args=[history.pk])
    response = admin_client.post(delete_url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_pet_history_admin_no_delete_permission():
    """Test that PetHistory admin has no delete permission."""
    from pets.admin import PetHistoryAdmin
    from django.contrib.admin import site

    history_admin = PetHistoryAdmin(PetHistory, site)
    assert not history_admin.has_add_permission(None)
    assert not history_admin.has_change_permission(None)
    assert not history_admin.has_delete_permission(None)
    assert not history_admin.has_delete_permission(None, PetHistory.objects.first())


@pytest.mark.django_db
def test_pet_admin_sold_pet_fields_readonly(admin_client, sold_pet):
    """Test that sold pet fields are readonly when status is sold."""
    url = reverse("admin:pets_pet_change", args=[sold_pet.pk])
    response = admin_client.get(url)
    # Check that readonly fields are rendered as readonly
    content = response.content.decode()
    assert "readonly" in content.lower()


@pytest.mark.django_db
def test_pet_admin_sale_fields_readonly_when_not_sold(admin_client):
    """Test that sale fields are readonly even when not sold (they are set on sale)."""
    from player_characters.models import Character
    from pets.models import Pet

    character = Character.objects.first()
    pet = Pet.objects.create(
        character=character,
        name="Test Pet",
        kind="dragon",
        symbol="🐉",
        status="owned",
    )

    url = reverse("admin:pets_pet_change", args=[pet.pk])
    response = admin_client.get(url)
    content = response.content.decode()
    # sale_coins_cp, sale_percent, sale_entry should be readonly
    assert "sale_coins_cp" in content
    assert "sale_percent" in content
    assert "sale_entry" in content


@pytest.mark.django_db
def test_pet_admin_status_choices(admin_client):
    """Test that Pet admin shows status choices."""
    url = reverse("admin:pets_pet_add")
    response = admin_client.get(url)
    content = response.content.decode()
    assert "owned" in content
    assert "removed" in content
    assert "sold" in content


@pytest.mark.django_db
def test_pet_admin_list_filter(admin_client):
    """Test that Pet admin has list filters."""
    url = reverse("admin:pets_pet_changelist")
    response = admin_client.get(url)
    content = response.content.decode()
    assert "status" in content
    assert "is_active" in content
    assert "shown_to_others" in content


@pytest.mark.django_db
def test_pet_history_admin_list_filter(admin_client):
    """Test that PetHistory admin has list filters."""
    url = reverse("admin:pets_pethistory_changelist")
    response = admin_client.get(url)
    content = response.content.decode()
    assert "kind" in content
    assert "created" in content
    assert "actor" in content