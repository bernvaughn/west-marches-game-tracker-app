"""Views for enchantment list, create, edit, retire, restore and delete (club admin only)."""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count, ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from accounts.htmx import htmx_or_redirect, render_modal_or_page
from accounts.permissions import club_admin_required
from items.enchanting import generated_name
from items.enchantment_forms import EnchantmentForm
from items.models import Enchantment, Item


def _list_url(request):
    """List URL, keeping the retired filter the action started from."""
    url = reverse("items:enchantments", args=[request.club.slug])
    if request.POST.get("retired") == "1" or request.GET.get("retired") == "1":
        return f"{url}?retired=1"
    return url


SAMPLE_BASE_LIMIT = 200


def _base_items(club):
    """This club's items that can be enchanted, before tag conditions."""
    return Item.objects.for_club(club).filter(
        retired=False, base_item__isnull=True, rarity="", is_container=False
    )


def _sample_bases(club):
    """Items offered as the sample base in the live preview."""
    return list(_base_items(club).order_by("name")[:SAMPLE_BASE_LIMIT])


def _count_eligible(club, cleaned):
    """Count eligible bases from cleaned form tags (the enchantment is not saved yet)."""
    qs = _base_items(club)
    for tag in cleaned.get("require_all") or []:
        qs = qs.filter(tags=tag)
    require_any = list(cleaned.get("require_any") or [])
    if require_any:
        qs = qs.filter(tags__in=require_any)
    require_none = list(cleaned.get("require_none") or [])
    if require_none:
        qs = qs.exclude(tags__in=require_none)
    return qs.distinct().count()


def _protected_message(name, count):
    """Refusal message for deleting an enchantment that still has generated items."""
    noun = "item" if count == 1 else "items"
    verb = "uses" if count == 1 else "use"
    return f"Cannot delete {name}: {count} generated {noun} still {verb} it. Retire it instead."


@club_admin_required
def enchantment_list(request, club_slug):
    """List all enchantments for the club, with generated-item count."""
    enchantments = (
        Enchantment.objects.filter(club=request.club)
        .annotate(generated_count=Count("generated_items"))
        .order_by("name_pattern")
    )
    show_retired = request.GET.get("retired") == "1"
    retired_count = enchantments.filter(retired=True).count()
    if not show_retired:
        enchantments = enchantments.filter(retired=False)

    ctx = {
        "club": request.club,
        "enchantments": enchantments,
        "show_retired": show_retired,
        "retired_count": retired_count,
        "page_title": "Enchantments",
    }
    return render(request, "items/enchantments/list.html", ctx)


@club_admin_required
def enchantment_create(request, club_slug):
    """Full-page form to create a new enchantment."""
    if request.method == "POST":
        form = EnchantmentForm(request.club, data=request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
            except IntegrityError:
                form.add_error(
                    "name_pattern",
                    "An enchantment with this pattern already exists.",
                )
            else:
                messages.success(request, "Enchantment created.")
                return redirect("items:enchantments", request.club.slug)
    else:
        form = EnchantmentForm(request.club)
    ctx = {
        "club": request.club,
        "form": form,
        "sample_bases": _sample_bases(request.club),
        "page_title": "New enchantment",
    }
    return render(request, "items/enchantments/form.html", ctx)


@club_admin_required
def enchantment_edit(request, club_slug, pk):
    """Full-page form to edit an existing enchantment."""
    enchantment = get_object_or_404(Enchantment.objects.filter(club=request.club), pk=pk)

    if request.method == "POST":
        form = EnchantmentForm(request.club, data=request.POST, instance=enchantment)
        if form.is_valid():
            try:
                with transaction.atomic():
                    form.save()
            except IntegrityError as exc:
                # Duplicate pattern constraint: enchantment_unique_club_pattern_ci
                if "enchantment_unique_club_pattern_ci" in str(exc).lower():
                    form.add_error(
                        "name_pattern",
                        "An enchantment with this pattern already exists.",
                    )
                else:
                    raise
            else:
                messages.success(request, "Enchantment updated.")
                return redirect("items:enchantments", request.club.slug)
    else:
        form = EnchantmentForm(request.club, instance=enchantment)

    ctx = {
        "club": request.club,
        "form": form,
        "enchantment": enchantment,
        "sample_bases": _sample_bases(request.club),
        "page_title": f"Edit {enchantment}",
    }
    return render(request, "items/enchantments/form.html", ctx)


@club_admin_required
@require_POST
def enchantment_retire(request, club_slug, pk):
    """Retire an enchantment (POST only).

    Only the flag flips; the signals in ``items/signals.py`` retire the
    generated items for new use. Held items stay in ledgers and inventories.
    """
    enchantment = get_object_or_404(Enchantment.objects.filter(club=request.club), pk=pk)
    with transaction.atomic():
        enchantment.retired = True
        enchantment.save(update_fields=["retired"])
    messages.success(
        request,
        f"Retired {enchantment}. Its generated items are retired for new use; "
        "held items stay where they are.",
    )
    return htmx_or_redirect(request, _list_url(request), trigger={"enchantmentsChanged": True})


@club_admin_required
@require_POST
def enchantment_restore(request, club_slug, pk):
    """Restore a retired enchantment (POST only).

    Signals bring the generated items back unless their base item is retired.
    """
    enchantment = get_object_or_404(Enchantment.objects.filter(club=request.club), pk=pk)
    with transaction.atomic():
        enchantment.retired = False
        enchantment.save(update_fields=["retired"])
    messages.success(request, f"Restored {enchantment}.")
    return htmx_or_redirect(request, _list_url(request), trigger={"enchantmentsChanged": True})


@club_admin_required
@require_http_methods(["GET", "POST"])
def enchantment_delete(request, club_slug, pk):
    """Delete an enchantment: GET shows a confirm, POST deletes when unused.

    Deletion is refused while any generated item points at the enchantment
    (the FK is PROTECT). ``ProtectedError`` is caught as a second guard.
    """
    enchantment = get_object_or_404(Enchantment.objects.filter(club=request.club), pk=pk)
    generated_count = enchantment.generated_items.count()

    if request.method == "GET":
        ctx = {
            "club": request.club,
            "enchantment": enchantment,
            "generated_count": generated_count,
            "confirm_url": reverse(
                "items:enchantment_delete", args=[request.club.slug, enchantment.pk]
            ),
            "list_url": _list_url(request),
            "show_retired": request.GET.get("retired") == "1",
            "page_title": f"Delete {enchantment}?",
        }
        return render_modal_or_page(
            request,
            "items/enchantments/_delete_modal.html",
            "items/enchantments/delete.html",
            ctx,
        )

    # POST: recheck inside a transaction, then delete.
    name = str(enchantment)
    deleted = False
    try:
        with transaction.atomic():
            generated_count = enchantment.generated_items.count()
            if generated_count:
                messages.error(request, _protected_message(name, generated_count))
            else:
                enchantment.delete()
                deleted = True
    except ProtectedError:
        # A generated item appeared between the count and the delete.
        generated_count = enchantment.generated_items.count()
        messages.error(request, _protected_message(name, generated_count))
    if deleted:
        messages.success(request, f"Deleted {name}.")
    return htmx_or_redirect(request, _list_url(request), trigger={"enchantmentsChanged": True})


@club_admin_required
@require_POST
def enchantment_preview(request, club_slug):
    """Live preview of name, price and eligible-base count. Saves nothing."""
    form = EnchantmentForm(request.club, data=request.POST)
    if not form.is_valid():
        return render(request, "items/enchantments/_preview.html", {"invalid": True})

    bases = _sample_bases(request.club)
    base = bases[0] if bases else None
    try:
        wanted = int(request.POST.get("sample_base", ""))
    except ValueError:
        wanted = None
    for candidate in bases:
        if candidate.pk == wanted:
            base = candidate
            break

    cleaned = form.cleaned_data
    count = _count_eligible(request.club, cleaned)
    ctx = {"invalid": False, "base": base, "count": count}
    if base is not None:
        choices = cleaned.get("choices") or []
        pattern = Enchantment(name_pattern=cleaned["name_pattern"])
        ctx["name"] = generated_name(base, pattern, choices[0] if choices else "")
        ctx["price_cp"] = base.value_cp + (cleaned.get("flat") or 0) * base.value_units
    return render(request, "items/enchantments/_preview.html", ctx)
