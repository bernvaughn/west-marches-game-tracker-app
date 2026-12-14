from django.contrib import messages
from django.db import transaction
from django.db.models import Lower
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import club_admin_required
from shops.models import Shop, ShopEnchantment


def line_rows(shop):
    """Return a list of dicts, one per enchantment line for the shop."""
    lines = (
        ShopEnchantment.objects.filter(shop=shop)
        .select_related("enchantment")
        .order_by(Lower("enchantment__name_pattern"), "pk")
    )
    rows = []
    for line in lines:
        price = line.enchantment.flat_cp  # price per unit
        credit = line.enchantment.flat_cp * line.shop.buy_percent // 100
        per_unit = False  # This would be determined by enchantment properties
        rows.append(
            {
                "line": line,
                "price": price,
                "credit": credit,
                "per_unit": per_unit,
            }
        )
    return rows


@club_admin_required
def enchantment_line_add(request, shop_id):
    shop = get_object_or_404(Shop, pk=shop_id)
    if request.method == "POST":
        form = EnchantmentLineAddForm(request.POST, shop=shop)
        if form.is_valid():
            with transaction.atomic():
                line = form.save(commit=False)
                line.shop = shop
                line.save()
            messages.success(request, "Enchantment line added.")
            return redirect("shops:manage_edit", club_slug=shop.club.slug, shop_id=shop.pk)
    else:
        form = EnchantmentLineAddForm(shop=shop)
    return render(request, "shops/manage/enchantment_line_form.html", {"form": form, "shop": shop})


@club_admin_required
def enchantment_line_edit(request, shop_id, line_id):
    shop = get_object_or_404(Shop, pk=shop_id)
    line = get_object_or_404(ShopEnchantment, pk=line_id, shop=shop)
    if request.method == "POST":
        form = EnchantmentLineEditForm(request.POST, instance=line)
        if form.is_valid():
            with transaction.atomic():
                form.save()
            messages.success(request, "Enchantment line saved.")
            return redirect("shops:manage_edit", club_slug=shop.club.slug, shop_id=shop.pk)
    else:
        form = EnchantmentLineEditForm(instance=line)
    return render(request, "shops/manage/enchantment_line_form.html", {"form": form, "shop": shop, "line": line})


@club_admin_required
def enchantment_line_remove(request, shop_id, line_id):
    line = get_object_or_404(ShopEnchantment, pk=line_id, shop_id=shop_id)
    if request.method == "POST":
        line.delete()
        messages.success(request, "Enchantment line removed.")
        return redirect("shops:manage_edit", club_slug=shop_id, shop_id=shop_id)
    return render(request, "shops/manage/enchantment_line_remove.html", {"line": line})
