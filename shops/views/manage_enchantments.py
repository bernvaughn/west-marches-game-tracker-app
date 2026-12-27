from django.contrib import messages
from django.db.models.functions import Lower
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404
from items.enchanting import eligible_bases
from shops.enchant_lines import enchant_price, removal_buy_percent
from shops.forms.enchantment_lines import EnchantmentLineAddForm, EnchantmentLineEditForm
from shops.models import Shop, ShopEnchantment


def _back(club_slug, shop):
    return redirect(
        reverse("shops:manage_edit", args=[club_slug, shop.pk], fragment="enchantments")
    )


def _is_stacked_only(club, enchantment):
    bases = list(eligible_bases(club, enchantment).values_list("is_stacked", flat=True))
    return bool(bases) and all(bases)


def line_rows(shop):
    """One row per line for the shop form: prices for one unit, retired lines included."""
    lines = shop.enchantment_lines.select_related("enchantment").order_by(
        Lower("enchantment__name_pattern"), "pk"
    )
    rows = []
    for line in lines:
        enchantment = line.enchantment
        rows.append(
            {
                "line": line,
                "price": enchant_price(line),
                "credit": enchantment.flat_cp * removal_buy_percent(shop, enchantment) // 100,
                "per_unit": _is_stacked_only(shop.club, enchantment),
            }
        )
    return rows


@club_admin_required
def enchantment_line_add(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = EnchantmentLineAddForm(request.POST or None, shop=shop)
    if request.method == "POST" and form.is_valid():
        line = form.save(commit=False)
        line.shop = shop
        line.save()
        messages.success(request, "Enchantment line added.")
        return _back(club_slug, shop)
    return render(request, "shops/manage/enchantment_line_form.html", {"shop": shop, "form": form})


@club_admin_required
def enchantment_line_edit(request, club_slug, shop_id, line_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    line = club_get_object_or_404(request, ShopEnchantment, pk=line_id, shop=shop)
    form = EnchantmentLineEditForm(request.POST or None, instance=line)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Enchantment line saved.")
        return _back(club_slug, shop)
    return render(
        request,
        "shops/manage/enchantment_line_form.html",
        {"shop": shop, "line": line, "form": form},
    )


@club_admin_required
@require_POST
def enchantment_line_remove(request, club_slug, shop_id, line_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    line = club_get_object_or_404(request, ShopEnchantment, pk=line_id, shop=shop)
    line.delete()
    messages.success(request, "Enchantment line removed.")
    return _back(club_slug, shop)
