"""Helpers for the "Add to a shop" entry point on the item page."""

from django.db.models import Q
from django.urls import reverse

from shops.models import Shop
from shops.services import ordered_shops


def club_shops(club):
    return ordered_shops(Shop.objects.filter(club=club))


def takers(club, item):
    """Shops of the club that can take the item (a non-stacked item fits once per shop)."""
    shops = club_shops(club)
    if item.is_stacked:
        return shops
    return shops.exclude(Q(stock__item=item))


def stocking_shops(item):
    return ordered_shops(Shop.objects.filter(club=item.club, stock__item=item).distinct())


def add_to_shop_link(club, item):
    """Return ``(label, url)`` for the button. No shop in the club points to New shop."""
    if not Shop.objects.filter(club=club).exists():
        return "New shop", reverse("shops:manage_create", args=[club.slug])
    url = reverse("shops:stock_add_pick", args=[club.slug])
    return "Add to a shop", f"{url}?item={item.pk}"
