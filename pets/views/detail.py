"""Real implementation of the detail slice (P4: detail, edit, remove, reassign)."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import admin_or_gm_required, club_member_required
from pets.forms import PetFieldsForm
from pets.history import record_history
from pets.models import Pet
from pets.permissions import can_manage_pets, can_view_pet, owner_can_act
from pets.services.reassign import reassign_candidates, reassign_pet
from player_characters.models import Character


@club_member_required
def detail(request, club_slug, pet_id):
    """Show a pet and its history to the owner, GM, club admin and site admin."""
    pet = get_object_or_404(Pet.objects.for_club(request.club), pk=pet_id)
    if not can_view_pet(request.user, pet):
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied

    # Determine if the user can manage the pet (edit, remove, reassign)
    can_manage = can_manage_pets(request.user, pet.character.club)

    # Get history ordered oldest first, with actor pre-fetched
    history = pet.history.order_by("created").select_related("actor").all()

    # Determine if the pet is owned (status == OWNED) and user can act
    owner_can_act_val = owner_can_act(request.user, pet)

    # Determine if the user can copy (GM only)
    can_copy = can_manage and pet.status == Pet.Status.OWNED

    # Determine if action buttons should be shown (only for owned pets that user can manage)
    can_act = can_manage and pet.status == Pet.Status.OWNED

    context = {
        "pet": pet,
        "history": history,
        "can_manage": can_manage,
        "owner_can_act": owner_can_act_val,
        "can_copy": can_copy,
        "can_act": can_act,
        "club_slug": club_slug,
    }

    return render(request, "pets/detail.html", context)


@admin_or_gm_required
def edit(request, club_slug, pet_id):
    """GM or club admin edits a pet field."""
    pet = get_object_or_404(Pet.objects.for_club(request.club), pk=pet_id)
    if not can_manage_pets(request.user, pet.character.club):
        messages.error(request, "You do not have permission to edit this pet.")
        return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)
    if pet.status != Pet.Status.OWNED:
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied

    if request.method == "POST":
        form = PetFieldsForm(request.POST, instance=pet)
        if form.is_valid():
            # Check if any fields changed
            changed = form.changed_data
            if changed:
                # Save the form first
                form.save()
                # Record history for each changed field
                for field in changed:
                    old_value = form.initial.get(field)
                    new_value = form.cleaned_data.get(field)
                    # For value_cp, store as int
                    if field == "value_cp":
                        old_value = int(old_value) if old_value else 0
                        new_value = int(new_value) if new_value else 0
                    record_history(
                        pet,
                        kind="edited",
                        actor=request.user,
                        old={field: old_value},
                        new={field: new_value},
                    )
                messages.success(request, "Pet updated successfully.")
                return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)
            else:
                # No changes, no history entry
                messages.info(request, "No changes were made.")
                return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)
    else:
        form = PetFieldsForm(instance=pet)

    return render(
        request,
        "pets/detail_form.html",
        {"form": form, "pet": pet, "is_edit": True, "club_slug": club_slug},
    )


@admin_or_gm_required
def remove(request, club_slug, pet_id):
    """Confirm and then mark a pet as removed."""
    pet = get_object_or_404(Pet.objects.for_club(request.club), pk=pet_id)
    if not can_manage_pets(request.user, pet.character.club):
        messages.error(request, "You do not have permission to remove this pet.")
        return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)

    if request.method == "POST":
        # Capture old values before changing
        old_status = pet.status
        old_is_active = pet.is_active
        # Mark pet as removed
        pet.status = Pet.Status.REMOVED
        pet.is_active = False
        pet.shown_to_others = False
        pet.save()
        # Record history entry
        record_history(
            pet,
            kind="removed",
            actor=request.user,
            old={"status": old_status, "is_active": old_is_active},
            new={"status": "removed"},
        )
        messages.success(request, "Pet marked as removed.")
        return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)

    return render(request, "pets/detail_confirm_remove.html", {"pet": pet, "club_slug": club_slug})


@admin_or_gm_required
def reassign(request, club_slug, pet_id):
    """Select a new character to which to reassign the pet."""
    pet = get_object_or_404(Pet.objects.for_club(request.club), pk=pet_id)
    if not can_manage_pets(request.user, pet.character.club):
        messages.error(request, "You do not have permission to reassign this pet.")
        return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)
    if pet.status != Pet.Status.OWNED:
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied

    if request.method == "POST":
        new_character_id = request.POST.get("character_id")
        if not new_character_id or not new_character_id.isdigit():
            messages.error(request, "No character selected.")
            return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)

        new_character = get_object_or_404(
            Character.objects.for_club(request.club), pk=int(new_character_id)
        )

        # Validate candidate rules
        candidates = reassign_candidates(pet)
        if new_character not in candidates:
            messages.error(request, "You cannot reassign this pet to the selected character.")
            return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)

        # Perform reassign
        reassign_pet(pet, new_character, request.user)
        messages.success(request, "Pet reassigned successfully.")
        return redirect("pets:detail", club_slug=club_slug, pet_id=pet_id)

    # GET: show candidate list
    candidates = reassign_candidates(pet)
    return render(
        request,
        "pets/detail_reassign.html",
        {"pet": pet, "candidates": candidates, "club_slug": club_slug},
    )
