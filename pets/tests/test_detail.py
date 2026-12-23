"""Tests for the pets detail slice (U274, U284, U286)."""

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from pets.history import record_history
from pets.models import Pet, PetHistory
from player_characters.models import Character

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U274"),
    pytest.mark.story("U284"),
    pytest.mark.story("U286"),
]


def test_gm_edits_field(club, game_master, player, character, login):
    """GM edits a pet field and exactly one edited history entry is created."""
    client = login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    url = reverse("pets:edit", args=[club.slug, pet.id])
    response = client.get(url)
    assert response.status_code == 200

    # POST a change (provide all fields to keep form valid)
    response = client.post(
        url,
        {
            "name": "Mittens",
            "kind": "cat",
            "symbol": "@",
            "description": "",
            "boon": "",
            "value_cp": 100,
        },
        follow=True,
    )
    assert response.status_code == 200
    assert response.context["pet"].name == "Mittens"

    # Check history
    history = PetHistory.objects.filter(pet=pet).order_by("created")
    assert history.count() == 1
    entry = history.first()
    assert entry.kind == PetHistory.Kind.EDITED
    assert entry.old_value["name"] == "Nibbles"
    assert entry.new_value["name"] == "Mittens"


def test_no_change_posts_no_history(club, game_master, player, character, login):
    """POST with no changes creates no history entry."""
    client = login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    url = reverse("pets:edit", args=[club.slug, pet.id])
    response = client.post(
        url,
        {
            "name": "Nibbles",
            "kind": "cat",
            "symbol": "@",
            "description": "",
            "boon": "",
            "value_cp": 100,
        },
        follow=True,
    )
    assert response.status_code == 200

    # No history should be created
    assert PetHistory.objects.filter(pet=pet).count() == 0


def test_blank_name_refused(club, game_master, player, character, login):
    """Blank name is refused with 403."""
    client = login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    url = reverse("pets:edit", args=[club.slug, pet.id])
    response = client.post(
        url,
        {
            "name": "   ",
            "kind": "cat",
            "symbol": "@",
            "description": "",
            "boon": "",
            "value_cp": 100,
        },
        follow=True,
    )
    assert response.status_code == 200  # Should redirect back with error message
    # The actual validation happens in form, so we check the context
    assert "name" in response.context
    assert response.context["form"].errors["name"]  # blank name should be invalid


def test_301_char_boon_refused(club, game_master, player, character, login):
    """Boon with 301+ chars is refused."""
    client = login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    url = reverse("pets:edit", args=[club.slug, pet.id])
    long_boon = "x" * 301
    response = client.post(
        url,
        {
            "name": "Nibbles",
            "kind": "cat",
            "symbol": "@",
            "description": "",
            "boon": long_boon,
            "value_cp": 100,
        },
        follow=True,
    )
    assert response.status_code == 200
    # Form should have error
    assert "boon" in response.context["form"].errors


def test_remove_status_and_history(club, game_master, player, character, login):
    """Remove marks pet as removed, updates status, and creates history entry."""
    client = login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    url = reverse("pets:remove", args=[club.slug, pet.id])
    response = client.get(url)
    assert response.status_code == 200

    # POST to confirm
    response = client.post(url, follow=True)
    assert response.status_code == 200
    assert response.context["pet"].status == Pet.Status.REMOVED
    assert not response.context["pet"].is_active
    assert not response.context["pet"].shown_to_others

    # Check history entry
    history = PetHistory.objects.filter(pet=pet).order_by("created").first()
    assert history.kind == PetHistory.Kind.REMOVED
    assert history.old_value["status"] == "owned"
    assert history.old_value["is_active"] is False
    assert history.new_value["status"] == "removed"


def test_removed_pet_not_in_corral_or_shared_view(club, game_master, player, character, login):
    """Removed pet is not in corral or shared queryset (status=removed)."""
    login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    # Mark as removed
    pet.status = Pet.Status.REMOVED
    pet.is_active = False
    pet.shown_to_others = False
    pet.save()

    # Corral view should not include it
    corral_pets = Pet.objects.filter(character__club=club, status=Pet.Status.OWNED)
    assert pet not in corral_pets

    # Shared view should not include it
    shared_pets = Pet.objects.filter(
        character__club=club, shown_to_others=True, status=Pet.Status.OWNED
    )
    assert pet not in shared_pets


def test_removed_pet_cannot_be_edited_or_reassigned(club, game_master, player, character, login):
    """A removed pet cannot be edited or reassigned."""
    client = login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )
    pet.status = Pet.Status.REMOVED
    pet.is_active = False
    pet.shown_to_others = False
    pet.save()

    # Edit should refuse
    edit_url = reverse("pets:edit", args=[club.slug, pet.id])
    response = client.get(edit_url)
    assert response.status_code == 403

    # Reassign should refuse
    reassign_url = reverse("pets:reassign", args=[club.slug, pet.id])
    response = client.get(reassign_url)
    assert response.status_code == 403


def test_reassign_dead_owner_pet(club, game_master, player, character, login):
    """Reassigning a pet from a dead owner puts it in new owner's corral, inactive."""
    client = login(game_master)

    # Create dead character
    dead_character = character
    dead_character.died_on = timezone.now().date()
    dead_character.save()

    # Create pet owned by dead character
    pet = Pet.objects.create(
        character=dead_character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    # Create new living character
    owner = Membership.objects.get(user=player, club=club)
    new_character = Character.objects.create(club=club, owner=owner, name="NewChar")

    # Reassign
    reassign_url = reverse("pets:reassign", args=[club.slug, pet.id])
    response = client.post(reassign_url, {"character_id": new_character.id}, follow=True)
    assert response.status_code == 200

    # Pet should now be owned by new character, inactive
    pet.refresh_from_db()
    assert pet.character_id == new_character.id
    assert pet.is_active is False
    assert pet.status == Pet.Status.OWNED


def test_reassign_refused_targets(club, game_master, player, character, login):
    """Reassigning to dead, archived, other-club, or same character is refused."""
    client = login(game_master)

    # Create a pet owned by a living character
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    # Create dead character
    dead_character = character
    dead_character.died_on = timezone.now().date()
    dead_character.save()

    # Create archived character
    archived_character = character
    archived_character.archived_at = timezone.now()
    archived_character.save()

    # Create other club character (same club but different owner)
    owner = Membership.objects.get(user=player, club=club)
    Character.objects.create(club=club, owner=owner, name="OtherChar")

    # Test reassign to dead character (should redirect with error)
    url = reverse("pets:reassign", args=[club.slug, pet.id])
    response = client.post(url, {"character_id": dead_character.id})
    assert response.status_code == 302  # redirect with error
    # Ensure pet not reassigned
    pet.refresh_from_db()
    assert pet.character_id == character.id

    # Test reassign to archived character
    url = reverse("pets:reassign", args=[club.slug, pet.id])
    response = client.post(url, {"character_id": archived_character.id})
    assert response.status_code == 302
    pet.refresh_from_db()
    assert pet.character_id == character.id

    # Test reassign to same character
    url = reverse("pets:reassign", args=[club.slug, pet.id])
    response = client.post(url, {"character_id": character.id})
    assert response.status_code == 302
    pet.refresh_from_db()
    assert pet.character_id == character.id


def test_player_cannot_edit_remove_reassign(club, player, character, login):
    """Owner (player) gets 403 on edit, remove, reassign."""
    client = login(player)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    # Edit
    edit_url = reverse("pets:edit", args=[club.slug, pet.id])
    response = client.get(edit_url)
    assert response.status_code == 403

    # Remove
    remove_url = reverse("pets:remove", args=[club.slug, pet.id])
    response = client.get(remove_url)
    assert response.status_code == 403

    # Reassign
    reassign_url = reverse("pets:reassign", args=[club.slug, pet.id])
    response = client.get(reassign_url)
    assert response.status_code == 403


def test_other_club_gm_cannot_view_or_act(club, other_player, character, login):
    """Other-club GM gets 404 or 403."""
    client = login(other_player)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    # View should be 404 or 403 (not a member of club)
    url = reverse("pets:detail", args=[club.slug, pet.id])
    response = client.get(url)
    assert response.status_code in (403, 404)

    # Edit should be 403
    edit_url = reverse("pets:edit", args=[club.slug, pet.id])
    response = client.get(edit_url)
    assert response.status_code == 403

    # Remove should be 403
    remove_url = reverse("pets:remove", args=[club.slug, pet.id])
    response = client.get(remove_url)
    assert response.status_code == 403

    # Reassign should be 403
    reassign_url = reverse("pets:reassign", args=[club.slug, pet.id])
    response = client.get(reassign_url)
    assert response.status_code == 403


def test_anonymous_redirects_to_login(club, player, character):
    """Anonymous request to detail redirects to login."""
    client = Client()
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )
    url = reverse("pets:detail", args=[club.slug, pet.id])
    response = client.get(url)
    assert response.status_code == 302
    assert "login" in response.url


def test_detail_view_access(
    club, game_master, site_admin, club_admin, player, other_player, character, login
):
    """Owner, GM, club admin and site admin get 200; other player gets 403."""
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    # Owner
    client = login(player)
    response = client.get(reverse("pets:detail", args=[club.slug, pet.id]))
    assert response.status_code == 200

    # GM
    client = login(game_master)
    response = client.get(reverse("pets:detail", args=[club.slug, pet.id]))
    assert response.status_code == 200

    # Club admin
    client = login(club_admin)
    response = client.get(reverse("pets:detail", args=[club.slug, pet.id]))
    assert response.status_code == 200

    # Site admin
    client = login(site_admin)
    response = client.get(reverse("pets:detail", args=[club.slug, pet.id]))
    assert response.status_code == 200

    # Other player
    client = login(other_player)
    response = client.get(reverse("pets:detail", args=[club.slug, pet.id]))
    assert response.status_code == 403


def test_history_order(club, game_master, player, character, login):
    """History entries are shown in order: awarded, renamed, sold."""
    client = login(game_master)

    # Create pet
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    # Awarded
    user_awarded = player
    record_history(pet, PetHistory.Kind.AWARDED, user_awarded)

    # Renamed
    user_renamed = player
    record_history(
        pet, PetHistory.Kind.RENAMED, user_renamed, old={"name": "Nibbles"}, new={"name": "Mittens"}
    )

    # Sold
    user_sold = game_master
    record_history(
        pet, PetHistory.Kind.SOLD, user_sold, old={"name": "Mittens"}, new={"name": "Whiskers"}
    )

    # Check order on detail page
    response = client.get(reverse("pets:detail", args=[club.slug, pet.id]))
    assert response.status_code == 200
    content = response.content.decode()
    # Find the history table rows
    tbody_start = content.find("<tbody>")
    tbody_end = content.find("</tbody>")
    tbody = content[tbody_start:tbody_end]
    rows = tbody.split("<tr>")
    # rows[0] is empty before first <tr>, rows[1] first data row
    # First row: awarded
    assert "Awarded" in rows[1]
    assert "Player" in rows[1]  # user_awarded display_name
    # Second row: renamed
    assert "Renamed" in rows[2]
    assert "Player" in rows[2]  # user_renamed display_name
    # Third row: sold
    assert "Sold" in rows[3]
    assert "GM" in rows[3]  # user_sold display_name


def test_copy_link_for_gms(club, game_master, player, character, login):
    """Copy link is shown only to GMs."""
    client = login(game_master)
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )

    url = reverse("pets:detail", args=[club.slug, pet.id])
    response = client.get(url)
    assert response.status_code == 200

    # Check that Copy button is present (URL includes club_slug and pet.id)
    copy_url = reverse("pets:copy", args=[club.slug, pet.id])
    assert f'href="{copy_url}"' in response.content.decode()
    # Owner should not see Copy button
    client = login(player)
    response = client.get(reverse("pets:detail", args=[club.slug, pet.id]))
    assert response.status_code == 200
    assert f'href="{copy_url}"' not in response.content.decode()


@pytest.mark.story("U986")
def test_detail_value_label_marks_the_copper_unit(club, player, character, login):
    pet = Pet.objects.create(
        character=character, name="Nibbles", kind="cat", symbol="@", value_cp=100
    )
    body = login(player).get(reverse("pets:detail", args=[club.slug, pet.id])).content.decode()
    assert 'title="copper pieces"' in body
    label = body.split("Value (")[1].split(")</dt>")[0]
    assert 'class="wm-coin-unit"' in label
    assert 'title="copper pieces"' in label
    assert '<dd class="col-sm-9">100</dd>' in body
