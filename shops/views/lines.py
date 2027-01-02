from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse

from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404
from shops.first_steps import mark_shop_checked
from shops.forms.lines import ShopLinesForm, line_cases
from shops.models import Shop


@club_admin_required
def shop_lines(request, club_slug, shop_id):
    mark_shop_checked(request)
    shop = club_get_object_or_404(request, Shop, pk=shop_id)
    form = ShopLinesForm(request.POST or None, instance=shop)
    back_url = reverse("shops:manage_edit", args=[club_slug, shop.pk], fragment="shopkeeper-lines")
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Shopkeeper lines saved.")
        return redirect(back_url)
    return render(
        request,
        "shops/manage/lines.html",
        {
            "shop": shop,
            "form": form,
            "back_url": back_url,
            "back_label": f"Back to Edit {shop.name}",
            "keeper": shop.keeper_name or "the shopkeeper",
            "cases": line_cases(form, shop),
        },
    )
