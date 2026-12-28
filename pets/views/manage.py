"""Manage slice: the pet list and the create / copy award forms (U271, U272, U273)."""

from django import forms
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts import activity
from accounts.permissions import admin_or_gm_required, can_see_email
from accounts.scoping import club_get_object_or_404
from core.numbers import int_or
from pets.forms import PetFieldsForm
from pets.models import Pet
from pets.services.award import AwardError, award_pet
from player_characters.models import Character

PAGE_SIZE = 24
STATUS_FILTERS = {"owned", "removed", "sold"}


class AwardPetForm(PetFieldsForm):
    """PetFieldsForm plus a required character.

    The character queryset covers this club's living, not-archived characters,
    ordered by name, each labelled with its owner's name. A hand-sent pk for a
    dead, archived or other-club character fails with the U146 message.
    """

    character = forms.ModelChoiceField(
        queryset=Character.objects.none(),
        required=True,
        error_messages={
            "invalid_choice": "Dead or archived characters cannot get a pet.",
        },
    )

    class Meta(PetFieldsForm.Meta):
        fields = PetFieldsForm.Meta.fields

    def __init__(self, club, *args, show_email=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["character"].queryset = activity.rank_queryset(
            Character.objects.for_club(club)
            .living()
            .not_archived()
            .present()
            .order_by("name", "pk"),
            activity.club_statuses(club),
            "owner_id",
        )

        def label(character):
            user = character.owner.user
            who = (user.display_name or user.email) if show_email else str(user)
            return f"{character.name} — {who}"

        self.fields["character"].label_from_instance = label


def _error_summary(form):
    """Return [(message, anchor)] for the form's errors, in page order."""
    entries = []
    for field in form:
        if field.errors:
            entries.append((field.errors[0], f"#{field.id_for_label}"))
    if form.non_field_errors():
        entries.append((form.non_field_errors()[0], "#id_character"))
    return entries


def _manage_url(club):
    return reverse("pets:manage", args=[club.slug])


def _character_from_get(request, club):
    """Return the club character pk from GET, or None when the value is bad."""
    value = request.GET.get("character")
    if value is None:
        return None
    character_id = int_or(value)
    if character_id is None:
        return None
    if Character.objects.for_club(club).filter(pk=character_id).exists():
        return character_id
    return None


@admin_or_gm_required
def manage(request, club_slug):
    """List every pet in the club, filtered by character and status, 24 per page."""
    club = request.club
    pets_qs = (
        Pet.objects.for_club(club)
        .select_related("character", "character__owner__user")
        .order_by("name", "pk")
    )
    selected_character = _character_from_get(request, club)
    if selected_character is not None:
        pets_qs = pets_qs.filter(character_id=selected_character)
    status = request.GET.get("status")
    if status in STATUS_FILTERS:
        pets_qs = pets_qs.filter(status=status)

    paginator = Paginator(pets_qs, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "club": club,
        "page_obj": page_obj,
        "characters": Character.objects.for_club(club).order_by("name", "pk"),
        "selected_character": selected_character,
        "selected_status": status if status in STATUS_FILTERS else "",
        "create_url": reverse("pets:create", args=[club.slug]),
        "manage_url": _manage_url(club),
    }
    return render(request, "pets/manage.html", context)


@admin_or_gm_required
def create(request, club_slug):
    """Create and award a pet in one step."""
    club = request.club
    preselected = _character_from_get(request, club)
    if request.method == "POST":
        form = AwardPetForm(club, request.POST, show_email=can_see_email(request.user, club))
        if form.is_valid():
            data = form.cleaned_data
            character = data.pop("character")
            try:
                pet = award_pet(club=club, character=character, data=data, actor=request.user)
            except AwardError as exc:
                form.add_error("character", exc)
            else:
                messages.success(request, f"Awarded {pet.name} to {character.name}.")
                return redirect(f"{_manage_url(club)}?character={character.pk}")
        return render(
            request,
            "pets/form.html",
            _form_context(club, form, "New pet"),
        )
    initial = {"character": preselected} if preselected is not None else {}
    form = AwardPetForm(club, initial=initial, show_email=can_see_email(request.user, club))
    return render(request, "pets/form.html", _form_context(club, form, "New pet"))


@admin_or_gm_required
def copy(request, club_slug, pet_id):
    """Copy a pet: the create form prefilled from the source pet."""
    club = request.club
    source = club_get_object_or_404(request, Pet, pk=pet_id)
    if request.method == "POST":
        form = AwardPetForm(club, request.POST, show_email=can_see_email(request.user, club))
        if form.is_valid():
            data = form.cleaned_data
            character = data.pop("character")
            try:
                pet = award_pet(
                    club=club, character=character, data=data, actor=request.user, source=source
                )
            except AwardError as exc:
                form.add_error("character", exc)
            else:
                messages.success(request, f"Copied {pet.name} to {character.name}.")
                return redirect(f"{_manage_url(club)}?character={character.pk}")
        return render(
            request,
            "pets/form.html",
            _form_context(club, form, "Copy pet", source=source),
        )
    initial = {
        "name": source.name,
        "kind": source.kind,
        "symbol": source.symbol,
        "description": source.description,
        "boon": source.boon,
        "value_cp": source.value_cp,
    }
    form = AwardPetForm(club, initial=initial, show_email=can_see_email(request.user, club))
    return render(request, "pets/form.html", _form_context(club, form, "Copy pet", source=source))


def _form_context(club, form, title, source=None):
    context = {
        "club": club,
        "form": form,
        "title": title,
        "error_summary": _error_summary(form),
        "manage_url": _manage_url(club),
    }
    if source is not None:
        context["source"] = source
    return context
