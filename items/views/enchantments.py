"""Views for enchantment list and create (club admin only)."""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from items.models import Enchantment


@club_admin_required
def enchantment_list(request):
    """List all enchantments for the club, with generated-item count."""
    enchantments = (
        Enchantment.objects.filter(club=request.club)
        .annotate(generated_count=Count("generated_items"))
        .order_by("name_pattern")
    )
    show_retired = request.GET.get("retired") == "1"
    if not show_retired:
        enchantments = enchantments.filter(retired=False)

    ctx = {
        "club": request.club,
        "enchantments": enchantments,
        "show_retired": show_retired,
        "retired_count": enchantments.filter(retired=True).count(),
    }
    return render(request, "items/enchantments/list.html", ctx)


@club_admin_required
def enchantment_create(request):
    """Full-page form to create a new enchantment."""
    if request.method == "POST":
        from .forms import EnchantmentForm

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
                return redirect("items:enchantments")
    else:
        from .forms import EnchantmentForm

        form = EnchantmentForm(request.club)
    ctx = {
        "club": request.club,
        "form": form,
        "page_title": "New enchantment",
    }
    return render(request, "items/enchantments/form.html", ctx)