"""Test starting_equipment MagicStartingSlot and MagicItemRequest admin: read-only."""

import pytest
from django.contrib import admin as django_admin
from django.urls import reverse

from accounts.models import Membership, User
from character_options.models import Background, CharacterClass
from player_characters.models import Character
from starting_equipment.models import MagicItemRequest, MagicStartingSlot


def _get_model_admin(model_class):
    """Get the registered ModelAdmin instance for a model."""
    return django_admin.site._registry.get(model_class)


@pytest.mark.django_db
def test_magic_starting_slot_admin_changelist_and_forms(
    site_admin, login, make_slot, character_level_5, make_magic_item
):
    """MagicStartingSlotAdmin: changelist, change form load (200); add form returns 403."""
    item = make_magic_item(name="Test Item", rarity="uncommon")
    slot = make_slot(
        character=character_level_5, rarity="uncommon", position=1, state="open", item=item
    )
    client = login(site_admin)

    changelist_url = reverse("admin:starting_equipment_magicstartingslot_changelist")

    # Changelist
    response = client.get(changelist_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Test Item" in content or str(slot.pk) in content

    # Change form (view-only)
    change_url = reverse("admin:starting_equipment_magicstartingslot_change", args=[slot.pk])
    response = client.get(change_url)
    assert response.status_code == 200

    # Add form returns 403
    add_url = reverse("admin:starting_equipment_magicstartingslot_add")
    response = client.get(add_url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_magic_item_request_admin_changelist_and_forms(
    site_admin, login, character_level_5, make_slot, make_magic_item
):
    """MagicItemRequestAdmin: changelist, change form load (200); add form returns 403."""
    club = character_level_5.club
    make_magic_item(name="Request Item", rarity="rare")
    slot = make_slot(
        character=character_level_5, rarity="rare", position=1, state="open", item=None
    )
    request_obj = MagicItemRequest.objects.create(
        club=club,
        character=character_level_5,
        slot=slot,
        name="Test Request",
        description="A test request",
        status=MagicItemRequest.Status.PENDING,
    )
    client = login(site_admin)

    changelist_url = reverse("admin:starting_equipment_magicitemrequest_changelist")

    # Changelist
    response = client.get(changelist_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Test Request" in content

    # Change form (view-only)
    change_url = reverse("admin:starting_equipment_magicitemrequest_change", args=[request_obj.pk])
    response = client.get(change_url)
    assert response.status_code == 200

    # Add form returns 403
    add_url = reverse("admin:starting_equipment_magicitemrequest_add")
    response = client.get(add_url)
    assert response.status_code == 403


@pytest.mark.django_db
def test_magic_starting_slot_permissions(site_admin):
    """MagicStartingSlotAdmin has add/change/delete permissions False."""
    model_admin = _get_model_admin(MagicStartingSlot)
    assert model_admin is not None

    # With no object
    assert model_admin.has_add_permission(None) is False
    assert model_admin.has_change_permission(None) is False
    assert model_admin.has_delete_permission(None) is False

    # With an object (create one via ORM)
    from accounts.models import Club

    club = Club.objects.create(name="Perm Club", slug="perm-club")
    user = User.objects.create_user("perm@example.com", password="pw", display_name="Perm")
    Membership.objects.create(user=user, club=club)
    class_opt = CharacterClass.objects.create(club=club, name="Fighter", is_active=True)
    bg_opt = Background.objects.create(club=club, name="Soldier", is_active=True)
    char = Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=user, club=club),
        name="Perm Char",
        char_class="Fighter",
        class_option=class_opt,
        background="Soldier",
        background_option=bg_opt,
        level=1,
    )
    slot = MagicStartingSlot.objects.create(character=char, rarity="common", position=1)

    assert model_admin.has_change_permission(None, slot) is False
    assert model_admin.has_delete_permission(None, slot) is False


@pytest.mark.django_db
def test_magic_item_request_permissions(site_admin):
    """MagicItemRequestAdmin has add/change/delete permissions False."""
    model_admin = _get_model_admin(MagicItemRequest)
    assert model_admin is not None

    # With no object
    assert model_admin.has_add_permission(None) is False
    assert model_admin.has_change_permission(None) is False
    assert model_admin.has_delete_permission(None) is False

    # With an object
    from accounts.models import Club

    club = Club.objects.create(name="Perm Club 2", slug="perm-club-2")
    user = User.objects.create_user("perm2@example.com", password="pw", display_name="Perm2")
    Membership.objects.create(user=user, club=club)
    class_opt = CharacterClass.objects.create(club=club, name="Fighter", is_active=True)
    bg_opt = Background.objects.create(club=club, name="Soldier", is_active=True)
    char = Character.objects.create(
        club=club,
        owner=Membership.objects.get(user=user, club=club),
        name="Perm Char 2",
        char_class="Fighter",
        class_option=class_opt,
        background="Soldier",
        background_option=bg_opt,
        level=1,
    )
    slot = MagicStartingSlot.objects.create(character=char, rarity="common", position=1)
    request_obj = MagicItemRequest.objects.create(
        club=club,
        character=char,
        slot=slot,
        name="Perm Request",
        description="A request",
        status=MagicItemRequest.Status.PENDING,
    )

    assert model_admin.has_change_permission(None, request_obj) is False
    assert model_admin.has_delete_permission(None, request_obj) is False


@pytest.mark.django_db
def test_magic_starting_slot_post_change_does_not_alter(
    site_admin, login, make_slot, character_level_5, make_magic_item
):
    """POST to MagicStartingSlot change URL does not alter the row."""
    item = make_magic_item(name="Original Item", rarity="uncommon")
    slot = make_slot(
        character=character_level_5, rarity="uncommon", position=1, state="open", item=item
    )
    client = login(site_admin)
    change_url = reverse("admin:starting_equipment_magicstartingslot_change", args=[slot.pk])

    # GET to get CSRF and form
    response = client.get(change_url)
    assert response.status_code == 200

    # POST the same data (simulate form submit)
    data = {
        "character": str(slot.character.pk),
        "rarity": slot.rarity,
        "position": str(slot.position),
        "state": slot.state,
        "item": str(slot.item.pk) if slot.item else "",
        "request": "",
    }
    response = client.post(change_url, data, follow=True)
    # Should be 403 because change permission is False
    assert response.status_code == 403

    slot.refresh_from_db()
    assert slot.item == item
    assert slot.state == "open"


@pytest.mark.django_db
def test_magic_item_request_post_change_does_not_alter(
    site_admin, login, character_level_5, make_slot, make_magic_item
):
    """POST to MagicItemRequest change URL does not alter the row."""
    club = character_level_5.club
    slot = make_slot(
        character=character_level_5, rarity="rare", position=1, state="open", item=None
    )
    request_obj = MagicItemRequest.objects.create(
        club=club,
        character=character_level_5,
        slot=slot,
        name="Original Request",
        description="Original description",
        status=MagicItemRequest.Status.PENDING,
    )
    client = login(site_admin)
    change_url = reverse("admin:starting_equipment_magicitemrequest_change", args=[request_obj.pk])

    # GET to get CSRF and form
    response = client.get(change_url)
    assert response.status_code == 200

    # POST the same data
    data = {
        "club": str(club.pk),
        "character": str(character_level_5.pk),
        "slot": str(slot.pk),
        "name": "Original Request",
        "description": "Original description",
        "status": MagicItemRequest.Status.PENDING,
        "decided_by": "",
        "decided_at": "",
        "decision_note": "",
        "message": "",
    }
    response = client.post(change_url, data, follow=True)
    # Should be 403 because change permission is False
    assert response.status_code == 403

    request_obj.refresh_from_db()
    assert request_obj.name == "Original Request"
    assert request_obj.status == MagicItemRequest.Status.PENDING


@pytest.mark.django_db
@pytest.mark.parametrize(
    "filter_param",
    [
        "state",
        "rarity",
        "character__club",
    ],
)
def test_magic_starting_slot_list_filters(
    site_admin, login, make_slot, character_level_5, make_magic_item, filter_param
):
    """MagicStartingSlotAdmin list filters load with 200."""
    item = make_magic_item(name="Filter Item", rarity="uncommon")
    make_slot(character=character_level_5, rarity="uncommon", position=1, state="open", item=item)
    client = login(site_admin)
    changelist_url = reverse("admin:starting_equipment_magicstartingslot_changelist")

    if "club" in filter_param:
        param_value = character_level_5.club.pk
    else:
        param_value = "open"
    response = client.get(f"{changelist_url}?{filter_param}={param_value}")
    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    "filter_param",
    [
        "status",
        "club",
    ],
)
def test_magic_item_request_list_filters(
    site_admin, login, character_level_5, make_slot, make_magic_item, filter_param
):
    """MagicItemRequestAdmin list filters load with 200."""
    club = character_level_5.club
    slot = make_slot(
        character=character_level_5, rarity="rare", position=1, state="open", item=None
    )
    MagicItemRequest.objects.create(
        club=club,
        character=character_level_5,
        slot=slot,
        name="Filter Request",
        description="A request",
        status=MagicItemRequest.Status.PENDING,
    )
    client = login(site_admin)
    changelist_url = reverse("admin:starting_equipment_magicitemrequest_changelist")

    if filter_param == "club":
        param_value = club.pk
    else:
        param_value = "pending"
    response = client.get(f"{changelist_url}?{filter_param}={param_value}")
    assert response.status_code == 200


@pytest.mark.django_db
def test_magic_starting_slot_search(
    site_admin, login, make_slot, character_level_5, make_magic_item
):
    """MagicStartingSlotAdmin search (q=) loads with 200."""
    item = make_magic_item(name="Searchable Item", rarity="uncommon")
    make_slot(character=character_level_5, rarity="uncommon", position=1, state="open", item=item)
    client = login(site_admin)
    changelist_url = reverse("admin:starting_equipment_magicstartingslot_changelist")

    response = client.get(f"{changelist_url}?q=Searchable")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Searchable Item" in content


@pytest.mark.django_db
def test_magic_item_request_search(
    site_admin, login, character_level_5, make_slot, make_magic_item
):
    """MagicItemRequestAdmin search (q=) loads with 200."""
    club = character_level_5.club
    slot = make_slot(
        character=character_level_5, rarity="rare", position=1, state="open", item=None
    )
    MagicItemRequest.objects.create(
        club=club,
        character=character_level_5,
        slot=slot,
        name="Searchable Request",
        description="A searchable request",
        status=MagicItemRequest.Status.PENDING,
    )
    client = login(site_admin)
    changelist_url = reverse("admin:starting_equipment_magicitemrequest_changelist")

    response = client.get(f"{changelist_url}?q=Searchable")
    assert response.status_code == 200
    content = response.content.decode()
    assert "Searchable Request" in content


@pytest.mark.django_db
def test_club_scoped_manager_does_not_hide_admin_rows(
    site_admin, login, make_slot, character_level_5, make_magic_item, other_club
):
    """ClubScopedManager does not hide rows from superuser in admin."""
    # Create a slot in another club
    other_user = User.objects.create_user("other@example.com", password="pw", display_name="Other")
    Membership.objects.create(user=other_user, club=other_club)
    class_opt = CharacterClass.objects.get(club=other_club, name="Fighter")
    bg_opt = Background.objects.get(club=other_club, name="Soldier")
    other_char = Character.objects.create(
        club=other_club,
        owner=Membership.objects.get(user=other_user, club=other_club),
        name="Other Char",
        char_class="Fighter",
        class_option=class_opt,
        background="Soldier",
        background_option=bg_opt,
        level=1,
    )
    item = make_magic_item(name="Other Club Item", rarity="common", club=other_club)
    make_slot(character=other_char, rarity="common", position=1, state="open", item=item)

    client = login(site_admin)

    # Both slots should be visible to superuser
    changelist_url = reverse("admin:starting_equipment_magicstartingslot_changelist")
    response = client.get(changelist_url)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Other Club Item" in content

    # MagicItemRequest in other club
    other_slot = MagicStartingSlot.objects.create(character=other_char, rarity="common", position=2)
    MagicItemRequest.objects.create(
        club=other_club,
        character=other_char,
        slot=other_slot,
        name="Other Club Request",
        description="Request in other club",
        status=MagicItemRequest.Status.PENDING,
    )
    changelist_url2 = reverse("admin:starting_equipment_magicitemrequest_changelist")
    response = client.get(changelist_url2)
    assert response.status_code == 200
    content = response.content.decode()
    assert "Other Club Request" in content
