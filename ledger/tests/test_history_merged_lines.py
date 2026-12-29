"""History rows merge repeated items of one entry (story U2356)."""

import pytest
from django.urls import reverse

from items.models import Item
from ledger.lines import merge_item_lines, merged_items
from ledger.models import LedgerEntry, LedgerLine
from ledger.services import Line, record


@pytest.mark.story("U2356")
@pytest.mark.django_db
def test_history_shows_one_torch_row(club, player, character, login):
    torch = Item.objects.create(club=club, name="Torch")
    pelt = Item.objects.create(club=club, name="Wolf pelt")
    entry = record(
        character,
        LedgerEntry.Kind.AWARD,
        [Line(item=torch, quantity=1), Line(item=pelt, quantity=1), Line(item=torch, quantity=2)],
    )
    resp = login(player).get(reverse("ledger:character_history", args=[club.slug, character.pk]))
    assert resp.status_code == 200
    row = next(r for r in resp.context["entries"] if r.get("id") == entry.pk)
    assert [(ln.item.name, ln.quantity) for ln in row["lines"]] == [
        ("Torch", 3),
        ("Wolf pelt", 1),
    ]


@pytest.mark.story("U2356")
@pytest.mark.django_db
def test_merge_keeps_signs_apart_and_passes_coins(club, character):
    torch = Item.objects.create(club=club, name="Torch")
    entry = record(
        character, LedgerEntry.Kind.AWARD, [Line(coins=100), Line(item=torch, quantity=1)]
    )
    lines = list(entry.lines.order_by("id"))
    lines.append(LedgerLine(entry=entry, item=torch, quantity=-1))
    merged = merge_item_lines(lines)
    assert [(ln.item_id, ln.quantity, ln.coins) for ln in merged] == [
        (None, 0, 100),
        (torch.pk, 1, 0),
        (torch.pk, -1, 0),
    ]
    assert merged_items(lines) == []
