from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import admin_or_gm_required

from .models import LootParcel
from .parcels import ParcelForm, ParcelLineFormSet, check_not_empty, parcel_prefill, parcels_for


@admin_or_gm_required
def parcel_list(request, club_slug):
    """List all loot parcels for a club."""
    parcels = parcels_for(request.club)
    return render(
        request,
        "ledger/parcels/list.html",
        {
            "parcels": parcels,
            "club": request.club,
        },
    )


@admin_or_gm_required
def parcel_create(request, club_slug):
    """Create a new loot parcel."""
    if request.method == "POST":
        form = ParcelForm(request.POST, club=request.club)
        formset = ParcelLineFormSet(request.POST, prefix="line")
        formset.club = request.club
        if form.is_valid() and formset.is_valid():
            try:
                check_not_empty(form, formset)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                parcel = form.save(commit=False)
                parcel.club = request.club
                parcel.created_by = request.user
                parcel.save()
                formset.instance = parcel
                formset.save()
                return redirect("ledger:parcels", club_slug=request.club.slug)
    else:
        form = ParcelForm(club=request.club)
        formset = ParcelLineFormSet(prefix="line")
        formset.club = request.club
    return render(
        request,
        "ledger/parcels/form.html",
        {
            "form": form,
            "formset": formset,
            "club": request.club,
        },
    )


@admin_or_gm_required
def parcel_edit(request, club_slug, pk):
    """Edit an existing loot parcel."""
    parcel = get_object_or_404(LootParcel, pk=pk, club=request.club)
    if request.method == "POST":
        form = ParcelForm(request.POST, instance=parcel, club=request.club)
        formset = ParcelLineFormSet(request.POST, instance=parcel, prefix="line")
        formset.club = request.club
        if form.is_valid() and formset.is_valid():
            try:
                check_not_empty(form, formset)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                form.save()
                formset.save()
                return redirect("ledger:parcels", club_slug=request.club.slug)
    else:
        form = ParcelForm(instance=parcel, club=request.club)
        formset = ParcelLineFormSet(instance=parcel, prefix="line")
        formset.club = request.club
    return render(
        request,
        "ledger/parcels/form.html",
        {
            "form": form,
            "formset": formset,
            "club": request.club,
        },
    )


@admin_or_gm_required
def parcel_delete(request, club_slug, pk):
    """Delete a loot parcel."""
    parcel = get_object_or_404(LootParcel, pk=pk, club=request.club)
    if request.method == "POST":
        parcel.delete()
        return redirect("ledger:parcels", club_slug=request.club.slug)
    return render(
        request,
        "ledger/parcels/delete.html",
        {
            "parcel": parcel,
            "club": request.club,
        },
    )


def parcel_form_view(request, pk):
    """Handle both create and edit views."""
    if pk:
        parcel = get_object_or_404(LootParcel, pk=pk, club=request.club)
    else:
        parcel = None
    if request.method == "POST":
        form = ParcelForm(request.POST, instance=parcel, club=request.club)
        formset = ParcelLineFormSet(request.POST, instance=parcel, prefix="line")
        formset.club = request.club
        if form.is_valid() and formset.is_valid():
            try:
                check_not_empty(form, formset)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                with transaction.atomic():
                    if not parcel:
                        form.instance.club = request.club
                        form.instance.created_by = request.user
                    form.save()
                    formset.save()
                return redirect("ledger:parcels", club_slug=request.club.slug)
    else:
        form = ParcelForm(instance=parcel, club=request.club)
        formset = ParcelLineFormSet(instance=parcel, prefix="line")
        formset.club = request.club
    return render(
        request,
        "ledger/parcels/form.html",
        {
            "form": form,
            "formset": formset,
            "club": request.club,
        },
    )


def parcel_list_json(request):
    """JSON endpoint for parcel list (used by AJAX)."""
    parcels = parcels_for(request.club)
    data = []
    for parcel in parcels:
        data.append(
            {
                "id": parcel.id,
                "name": parcel.name,
                "coins": parcel.coins,
                "created_by": parcel.created_by_id,
                "updated": parcel.updated,
            }
        )
    return JsonResponse(data, safe=False)


def parcel_prefill_view(request):
    """View for the parcel picker form."""
    parcel_id = request.GET.get("parcel")
    if not parcel_id or not parcel_id.isdigit():
        return redirect(request.path)
    parcel = get_object_or_404(LootParcel, pk=int(parcel_id), club=request.club)
    prefill_data = parcel_prefill(parcel)
    return render(
        request,
        "ledger/parcels/_parcel_picker.html",
        {
            "parcel": parcel,
            "prefill_data": prefill_data,
            "club": request.club,
        },
    )
