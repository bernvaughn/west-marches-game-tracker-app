from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404

from .models import LootParcel
from .parcels import ParcelForm, ParcelLineFormSet, check_not_empty, parcels_for

DUPLICATE = "A parcel with this name already exists."


@admin_or_gm_required
def parcel_list(request, club_slug):
    """List all loot parcels for a club."""
    parcels = parcels_for(request.club).prefetch_related("lines__item")
    return render(request, "ledger/parcels/list.html", {"parcels": parcels, "club": request.club})


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def parcel_create(request, club_slug):
    return _form_view(request, None)


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def parcel_edit(request, club_slug, pk):
    parcel = club_get_object_or_404(request, LootParcel, pk=pk)
    return _form_view(request, parcel)


@admin_or_gm_required
@require_POST
def parcel_delete(request, club_slug, pk):
    parcel = club_get_object_or_404(request, LootParcel, pk=pk)
    name = parcel.name
    parcel.delete()
    messages.success(request, f"Deleted {name}. Awards already given stay.")
    return redirect("ledger:parcels", club_slug=request.club.slug)


def _form_view(request, parcel):
    club = request.club
    if request.method == "POST":
        form = ParcelForm(request.POST, instance=parcel, club=club)
        formset = ParcelLineFormSet(request.POST, instance=parcel, prefix="line")
        formset.club = club
        if form.is_valid() and formset.is_valid():
            try:
                check_not_empty(form, formset)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                try:
                    with transaction.atomic():
                        saved = form.save(commit=False)
                        if parcel is None:
                            saved.club = club
                            saved.created_by = request.user
                        saved.save()
                        formset.instance = saved
                        formset.save()
                except IntegrityError:
                    form.add_error("name", DUPLICATE)
                else:
                    messages.success(request, "Parcel saved.")
                    return redirect("ledger:parcels", club_slug=club.slug)
    else:
        form = ParcelForm(instance=parcel, club=club)
        formset = ParcelLineFormSet(instance=parcel, prefix="line")
        formset.club = club
    return render(
        request, "ledger/parcels/form.html", {"form": form, "formset": formset, "club": club}
    )
