from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_get_object_or_404
from map.models import Location

from .models import LootParcel
from .parcels import DUPLICATE_NAME, ParcelForm, ParcelLineFormSet, check_not_empty, parcel_total_cp


@admin_or_gm_required
def parcel_list(request, club_slug):
    """List all loot parcels for a club."""
    parcels = (
        LootParcel.objects.for_club(request.club)
        .select_related(
            "location",
            "given_out_wrapup__session",
            "given_out_wrapup__table__gm",
            "given_out_wrapup__created_by",
        )
        .prefetch_related("lines__item")
    )
    places = (
        Location.objects.for_club(request.club)
        .filter(loot_parcels__isnull=False)
        .select_related("tile__map")
        .order_by("tile__map__name", "name")
        .distinct()
    )
    chosen = request.GET.get("location", "")
    if chosen == "none":
        parcels = parcels.filter(location=None)
    elif chosen.isdigit() and any(p.pk == int(chosen) for p in places):
        parcels = parcels.filter(location_id=int(chosen))
    else:
        chosen = ""
    for parcel in parcels:
        parcel.total_cp = parcel_total_cp(parcel)
    context = {"parcels": parcels, "club": request.club, "places": places, "chosen": chosen}
    return render(request, "ledger/parcels/list.html", context)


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


@transaction.atomic
def _form_view(request, parcel):
    club = request.club
    if request.method == "POST":
        if parcel:
            parcel = LootParcel.objects.select_for_update().get(pk=parcel.pk)
        form = ParcelForm(request.POST, instance=parcel, club=club)
        formset = ParcelLineFormSet(
            request.POST, instance=parcel, prefix="line", form_kwargs={"club": club}
        )
        if form.is_valid() and formset.is_valid():
            check_not_empty(form, formset)
            if not form.errors:
                try:
                    with transaction.atomic():
                        saved = form.save(commit=False)
                        if parcel is None:
                            saved.club = club
                            saved.created_by = request.user
                        if not saved.one_time:
                            saved.given_out_wrapup = None
                        saved.save()
                        formset.instance = saved
                        formset.save()
                except IntegrityError:
                    form.add_error("name", DUPLICATE_NAME)
                else:
                    messages.success(request, "Parcel saved.")
                    return redirect("ledger:parcels", club_slug=club.slug)
    else:
        form = ParcelForm(instance=parcel, club=club)
        formset = ParcelLineFormSet(instance=parcel, prefix="line", form_kwargs={"club": club})

    def in_use(f):
        return bool(f.instance.pk) or (f.is_bound and f.has_changed())

    filled = [f for f in formset.forms if in_use(f)]
    spares = [f for f in formset.forms if not in_use(f)]
    more = spares[1:]
    context = {
        "form": form,
        "total_cp": parcel_total_cp(parcel) if parcel else 0,
        "formset": formset,
        "club": club,
        "parcel": parcel,
        "rows_visible": filled + spares[:1],
        "rows_more": more,
        "rows_more_open": any(f.is_bound and f.errors for f in more),
    }
    return render(request, "ledger/parcels/form.html", context)
