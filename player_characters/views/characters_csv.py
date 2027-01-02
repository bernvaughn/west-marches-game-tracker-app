"""Download every character of the club as CSV (U593)."""

from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import Lower
from django.utils import timezone

from accounts.permissions import club_admin_required
from core.csv_cells import csv_response
from items.models import Item
from items.services import StackedPricingService
from ledger.models import LedgerLine
from play_sessions.core import club_today
from player_characters.classes import prefetch_classes
from player_characters.models import Character

HEADER = [
    "id",
    "name",
    "player",
    "status",
    "level",
    "classes",
    "species",
    "xp",
    "coins_gp",
    "held_item_value_gp",
    "created",
]


def _gp(copper):
    return (Decimal(copper) / 100).quantize(Decimal("0.01"))


def _status(character):
    if character.archived_at:
        return "archived"
    if character.died_on:
        return "dead"
    return "living"


def _balances(club):
    rows = (
        LedgerLine.objects.filter(entry__character__club=club)
        .values("entry__character_id")
        .annotate(total=Sum("coins"))
    )
    return {r["entry__character_id"]: r["total"] or 0 for r in rows}


def _item_values(club):
    """Held item value in copper per character, for every club character."""
    rows = (
        LedgerLine.objects.filter(entry__character__club=club, item__isnull=False)
        .values("entry__character_id", "item_id")
        .annotate(total=Sum("quantity"))
    )
    held = [(r["entry__character_id"], r["item_id"], r["total"] or 0) for r in rows]
    held = [h for h in held if h[2] > 0]
    if not held:
        return {}
    items = Item.objects.filter(club=club, pk__in={h[1] for h in held}).in_bulk()
    values = {}
    for char_id, item_id, qty in held:
        item = items.get(item_id)
        if item is None:
            continue
        if item.is_stacked:
            value = StackedPricingService.sale_price(item, qty, 100)
        else:
            value = item.value_cp * qty
        values[char_id] = values.get(char_id, 0) + value
    return values


def _row(character, balances, values):
    user = character.owner.user
    return [
        character.pk,
        character.name,
        user.display_name or user.email,
        _status(character),
        character.level,
        character.class_summary,
        character.species,
        character.xp,
        _gp(balances.get(character.pk, 0)),
        _gp(values.get(character.pk, 0)),
        timezone.localtime(character.created).date().isoformat(),
    ]


@club_admin_required
def characters_csv(request, club_slug):
    club = request.club
    characters = prefetch_classes(
        Character.objects.filter(club=club).select_related("owner__user")
    ).order_by(Lower("name"), "pk")
    balances = _balances(club)
    values = _item_values(club)
    rows = [_row(c, balances, values) for c in characters]
    filename = f"characters-{club.slug}-{club_today(club).isoformat()}.csv"
    return csv_response(filename, HEADER, rows)
