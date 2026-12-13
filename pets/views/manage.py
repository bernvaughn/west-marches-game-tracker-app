"""Views for the manage slice (P3: manage, create, copy)."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from accounts.permissions import admin_or_gm_required
from pets.forms import PetFieldsForm
from pets.models import Pet, PetHistory
from pets.services import award_pet
from pets.permissions import AwardError
from player_characters.models import Character


@admin_or_gm_required
def manage(request, club_slug):
    """List all pets for a club, with filters and pagination."""
    pets_qs = Pet.objects.for_club(request.club).select_related("character", "character__owner__user")
    
    # Apply filters
    character_id = request.GET.get("character")
    status = request.GET.get("status")
    if character_id:
        try:
            character_pk = int(character_id)
            pets_qs = pets_qs.filter(character_id=character_pk)
        except ValueError:
            pass  # Invalid character ID, ignore
    if status in ("owned", "removed", "sold"):
        pets_qs = pets_qs.filter(status=status)
    
    # Paginate
    from django.core.paginator import Paginator
    paginator = Paginator(pets_qs, 24)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    
    context = {
        "page_obj": page_obj,
        "paginator": paginator,
    }
    return render(request, "pets/templates/pets/manage.html", context)


@admin_or_gm_required
def create(request, club_slug):
    """Render the pet creation form and award a pet on POST."""
    if request.method == "POST":
        form = PetFieldsForm(request.POST)
        if form.is_valid():
            # Get the character from the form
            character_id = request.POST.get("character")
            if character_id:
                try:
                    character = Character.objects.get(pk=character_id)
                except Character.DoesNotExist:
                    form.add_error("character", "Invalid character selection.")
                    return render(request, "pets/templates/pets/form.html", {"form": form, "club_slug": club_slug})
            
                # Check if character is dead or archived before awarding
                try:
                    character.refresh_from_db(fields=["is_dead", "is_archived"])
                except Exception:
                    pass  # Character might not exist in DB; handle in award_pet
                
                try:
                    award_pet(
                        club=request.club,
                        character=character,
                        data=form.cleaned_data,
                        actor=request.user,
                        source=None,
                    )
                    messages.success(request, "Pet awarded successfully.")
                    return redirect("pets:manage", club_slug=club_slug)
                except AwardError as e:
                    form.add_error("character", str(e))
            
            form.add_error("character", "This field is required.")
            return render(request, "pets/templates/pets/form.html", {"form": form, "club_slug": club_slug})
    else:
        form = PetFieldsForm()
    
    return render(request, "pets/templates/pets/form.html", {"form": form, "club_slug": club_slug})


@admin_or_gm_required
def copy(request, club_slug, pet_id):
    """Render the copy form prefilled with source pet data and award a copy on POST."""
    pet = get_object_or_404(Pet, pk=pet_id, character__club=request.club)
    
    if request.method == "POST":
        form = PetFieldsForm(request.POST)
        if form.is_valid():
            # Get the character from the form
            character_id = request.POST.get("character")
            if character_id:
                try:
                    character = Character.objects.get(pk=character_id)
                except Character.DoesNotExist:
                    form.add_error("character", "Invalid character selection.")
                    return render(request, "pets/templates/pets/form.html", {"form": form, "club_slug": club_slug, "pet": pet})
                
                # Check if character is dead or archived before awarding
                try:
                    character.refresh_from_db(fields=["is_dead", "is_archived"])
                except Exception:
                    pass  # Character might not exist in DB; handle in award_pet
                
                try:
                    award_pet(
                        club=request.club,
                        character=character,
                        data=form.cleaned_data,
                        actor=request.user,
                        source=pet,
                    )
                    messages.success(request, "Pet copied successfully.")
                    return redirect("pets:manage", club_slug=club_slug)
                except AwardError as e:
                    form.add_error("character", str(e))
            
            form.add_error("character", "This field is required.")
            return render(request, "pets/templates/pets/form.html", {"form": form, "club_slug": club_slug, "pet": pet})
    else:
        form = PetFieldsForm(initial={
            "name": pet.name,
            "kind": pet.kind,
            "symbol": pet.symbol,
            "description": pet.description,
            "boon": pet.boon,
            "value_cp": pet.value_cp,
        })
    
    return render(request, "pets/templates/pets/form.html", {"form": form, "club_slug": club_slug, "pet": pet})