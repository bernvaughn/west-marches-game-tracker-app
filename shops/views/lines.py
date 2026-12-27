from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import admin_or_gm_required, is_club_admin
from accounts.scoping import club_get_object_or_404
from shops.first_steps import mark_shop_checked
from shops.forms.lines import ShopLinesForm
from shops.models import Shop


@admin_or_gm_required
def shop_lines(request, club_slug, shop_id):
    mark_shop_checked(request)
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = ShopLinesForm(request.POST or None, instance=shop)
    admin = is_club_admin(request.user, request.club)
    if admin:
        back_url = reverse(
            "shops:manage_edit", args=[club_slug, shop.pk], fragment="shopkeeper-lines"
        )
        back_label = f"Back to Edit {shop.name}"
    else:
        back_url = reverse("shops:detail", args=[club_slug, shop.pk])
        back_label = f"Back to {shop.name}"
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Shopkeeper lines saved.")
        if admin:
            return redirect(back_url)
        return redirect("shops:shop_lines", club_slug=club_slug, shop_id=shop.pk)
    return render(
        request,
        "shops/manage/lines.html",
        {"shop": shop, "form": form, "back_url": back_url, "back_label": back_label},
    )
