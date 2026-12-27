from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404
from shops.forms.manage import ShopBuyEntryAddForm, ShopBuyEntryEditForm, ShopBuyTagEntryAddForm
from shops.models import Shop, ShopBuyEntry, ShopBuyTagEntry


def _back(club_slug, shop):
    return redirect(reverse("shops:manage_edit", args=[club_slug, shop.pk], fragment="buy-list"))


@club_admin_required
def buy_entry_add(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = ShopBuyEntryAddForm(request.POST or None, shop=shop)
    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        entry.shop = shop
        entry.save()
        messages.success(request, "Item added to the buy list.")
        return _back(club_slug, shop)
    return render(request, "shops/manage/buy_entry_form.html", {"shop": shop, "form": form})


@club_admin_required
def buy_entry_edit(request, club_slug, shop_id, entry_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    entry = club_get_object_or_404(request, ShopBuyEntry, pk=entry_id, shop=shop)
    form = ShopBuyEntryEditForm(request.POST or None, instance=entry)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Buy list entry saved.")
        return _back(club_slug, shop)
    return render(
        request,
        "shops/manage/buy_entry_form.html",
        {"shop": shop, "entry": entry, "form": form},
    )


@club_admin_required
@require_POST
def buy_entry_remove(request, club_slug, shop_id, entry_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    entry = club_get_object_or_404(request, ShopBuyEntry, pk=entry_id, shop=shop)
    entry.delete()
    messages.success(request, "Item removed from the buy list.")
    return _back(club_slug, shop)


@club_admin_required
def buy_tag_entry_add(request, club_slug, shop_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = ShopBuyTagEntryAddForm(request.POST or None, shop=shop)
    if request.method == "POST" and form.is_valid():
        entry = form.save(commit=False)
        entry.shop = shop
        entry.save()
        messages.success(request, "Tag added to the buy list.")
        return _back(club_slug, shop)
    return render(request, "shops/manage/buy_tag_entry_form.html", {"shop": shop, "form": form})


@club_admin_required
@require_POST
def buy_tag_entry_remove(request, club_slug, shop_id, entry_id):
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    entry = club_get_object_or_404(request, ShopBuyTagEntry, pk=entry_id, shop=shop)
    entry.delete()
    messages.success(request, "Tag removed from the buy list.")
    return _back(club_slug, shop)
