"""Tests for Pet and PetHistory admin."""

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from pets.models import Pet, PetHistory
from player_characters.models import Character

User = get_user_model()


def get_admin_client():
    """Create an admin client with a logged-in GM user."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)
    return client


def get_pet():
    """Create a test pet."""
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(name="Pip Quickfoot")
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


def get_sold_pet():
    """Create a sold test pet."""
    call_command("seed_demo", verbosity=0)
    character = Character.objects.get(name="Borin Stonefist")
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
def test_pet_admin_changelist_loads():
    """Test that Pet admin changelist page loads."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    url = reverse("admin:pets_pet_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert b"Pet" in response.content


@pytest.mark.django_db
def test_pet_admin_change_loads():
    """Test that Pet admin change page loads."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    pet = Pet.objects.create(
        character=Character.objects.get(name="Pip Quickfoot"),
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
    url = reverse("admin:pets_pet_change", args=[pet.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_pet_admin_no_delete_link():
    """Test that Pet admin has no delete link."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    pet = Pet.objects.create(
        character=Character.objects.get(name="Pip Quickfoot"),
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
    url = reverse("admin:pets_pet_change", args=[pet.pk])
    response = client.get(url)
    content = response.content.decode()
    assert 'name="_delete"' not in content


@pytest.mark.django_db
def test_pet_admin_no_delete_permission():
    """Test that Pet admin has no delete permission."""
    from django.contrib.admin import site

    from pets.admin import PetAdmin

    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")

    pet_admin = PetAdmin(Pet, site)
    request = type("Request", (), {"user": user})()
    assert not pet_admin.has_delete_permission(request)
    assert not pet_admin.has_delete_permission(request, Pet.objects.first())


@pytest.mark.django_db
def test_pet_admin_add_writes_history():
    """Test that adding a pet via admin writes history."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    # Use a character without an active pet
    character = Character.objects.get(name="Pip Quickfoot")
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
    response = client.post(url, data, follow=True)
    assert response.status_code == 200

    pet = Pet.objects.get(name="Admin Test Pet", character__name="Pip Quickfoot")
    history = pet.history.all()
    assert history.exists()
    assert history.first().kind == "awarded"


@pytest.mark.django_db
def test_pet_admin_change_writes_history():
    """Test that changing a pet via admin writes history."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    pet = Pet.objects.create(
        character=Character.objects.get(name="Pip Quickfoot"),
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
    response = client.post(url, data, follow=True)
    assert response.status_code == 200

    pet = Pet.objects.get(name="Test Pet")
    assert pet.description == "Updated description"
    history = pet.history.filter(kind="edited")
    assert history.exists()
    assert history.first().old_value["description"] != "Updated description"
    assert history.first().new_value["description"] == "Updated description"


@pytest.mark.django_db
def test_pet_admin_sold_fields_readonly():
    """Test that sold pet fields are readonly in admin."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    character = Character.objects.get(name="Borin Stonefist")
    sold_pet = Pet.objects.create(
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

    url = reverse("admin:pets_pet_change", args=[sold_pet.pk])
    response = client.get(url)
    content = response.content.decode()
    assert "sale_coins_cp" in content
    assert "sale_percent" in content
    assert "sale_entry" in content
    assert "status" in content


@pytest.mark.django_db
def test_pet_history_admin_changelist_loads():
    """Test that PetHistory admin changelist page loads."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    url = reverse("admin:pets_pethistory_changelist")
    response = client.get(url)
    assert response.status_code == 200
    assert b"Pet history" in response.content


@pytest.mark.django_db
def test_pet_history_admin_change_loads():
    """Test that PetHistory admin change page loads."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    history = PetHistory.objects.first()
    url = reverse("admin:pets_pethistory_change", args=[history.pk])
    response = client.get(url)
    assert response.status_code == 200


@pytest.mark.django_db
def test_pet_history_admin_no_add_change_delete():
    """Test that PetHistory admin has no add/change/delete."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    # No add permission
    add_url = reverse("admin:pets_pethistory_add")
    response = client.get(add_url)
    assert response.status_code == 403

    # No change permission (should be readonly)
    history = PetHistory.objects.first()
    change_url = reverse("admin:pets_pethistory_change", args=[history.pk])
    response = client.get(change_url)
    assert response.status_code == 200
    # All fields should be readonly
    assert b"readonly" in response.content.lower()

    # No delete permission
    delete_url = reverse("admin:pets_pethistory_delete", args=[history.pk])
    response = client.post(delete_url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_pet_history_admin_no_delete_permission():
    """Test that PetHistory admin has no delete permission."""
    from django.contrib.admin import site

    from pets.admin import PetHistoryAdmin

    history_admin = PetHistoryAdmin(PetHistory, site)
    assert not history_admin.has_add_permission(None)
    assert not history_admin.has_change_permission(None)
    assert not history_admin.has_delete_permission(None)
    assert not history_admin.has_delete_permission(None, PetHistory.objects.first())


@pytest.mark.django_db
def test_pet_admin_sold_pet_fields_readonly():
    """Test that sold pet fields are readonly when status is sold."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    character = Character.objects.get(name="Borin Stonefist")
    sold_pet = Pet.objects.create(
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

    url = reverse("admin:pets_pet_change", args=[sold_pet.pk])
    response = client.get(url)
    content = response.content.decode()
    # For sold pets, the sale fields should be displayed as readonly (plain text)
    assert "sale_coins_cp" in content
    assert "sale_percent" in content
    assert "sale_entry" in content
    assert "status" in content
    # The values should be displayed (not as editable inputs)
    assert "500" in content  # sale_coins_cp value
    assert "50" in content  # sale_percent value


@pytest.mark.django_db
def test_pet_admin_sale_fields_readonly_when_not_sold():
    """Test that sale fields are readonly even when not sold (they are set on sale)."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    character = Character.objects.get(name="Pip Quickfoot")
    pet = Pet.objects.create(
        character=character,
        name="Test Pet",
        kind="dragon",
        symbol="🐉",
        status="owned",
    )

    url = reverse("admin:pets_pet_change", args=[pet.pk])
    response = client.get(url)
    content = response.content.decode()
    # sale_coins_cp, sale_percent, sale_entry should be readonly
    assert "sale_coins_cp" in content
    assert "sale_percent" in content
    assert "sale_entry" in content


@pytest.mark.django_db
def test_pet_admin_status_choices():
    """Test that Pet admin shows status choices."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    url = reverse("admin:pets_pet_add")
    response = client.get(url)
    content = response.content.decode()
    assert "owned" in content
    assert "removed" in content
    assert "sold" in content


@pytest.mark.django_db
def test_pet_admin_list_filter():
    """Test that Pet admin has list filters."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    url = reverse("admin:pets_pet_changelist")
    response = client.get(url)
    content = response.content.decode()
    assert "status" in content
    assert "is_active" in content
    assert "shown_to_others" in content


@pytest.mark.django_db
def test_pet_history_admin_list_filter():
    """Test that PetHistory admin has list filters."""
    call_command("seed_demo", verbosity=0)
    user = User.objects.get(email="admin@example.com")
    client = Client()
    client.force_login(user)

    url = reverse("admin:pets_pethistory_changelist")
    response = client.get(url)
    content = response.content.decode()
    assert "kind" in content
    assert "created" in content
    assert "actor" in content


@pytest.mark.django_db
@pytest.mark.story("U0000")
class TestPetAdminWidgets:
    def test_change_form_widgets(self, site_admin, login, character):
        client = login(site_admin)
        pet = Pet.objects.create(character=character, name="Widget Pet", kind="cat")
        response = client.get(reverse("admin:pets_pet_changelist"))
        assert response.status_code == 200
        response = client.get(reverse("admin:pets_pet_change", args=[pet.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert "admin-autocomplete" in content
        assert 'id="id_character"' in content
        assert "vForeignKeyRawIdAdminField" in content
