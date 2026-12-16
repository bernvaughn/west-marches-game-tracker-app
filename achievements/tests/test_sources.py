import pytest

from achievements.sources import counted_entries, counted_lines
from ledger.models import LedgerEntry, LedgerLine

K = LedgerEntry.Kind


def _entry(club, character, kind, note="", reverses=None):
    return LedgerEntry.objects.create(
        club=club, character=character, kind=kind, note=note, reverses=reverses
    )


@pytest.mark.story("U521")
def test_counted_entries_leave_out_non_gains(club, character):
    start = _entry(club, character, K.AWARD, "Starting equipment: Fighter")
    magic = _entry(club, character, K.AWARD, "Magic starting item")
    adj = _entry(club, character, K.ADJUSTMENT)
    undone = _entry(club, character, K.AWARD, "Loot")
    rev = _entry(club, character, K.REVERSAL, reverses=undone)
    plain = _entry(club, character, K.AWARD, "Loot")
    bought = _entry(club, character, K.PURCHASE)
    kept = set(counted_entries().values_list("pk", flat=True))
    assert kept == {plain.pk, bought.pk}
    assert not kept & {start.pk, magic.pk, adj.pk, undone.pk, rev.pk}


@pytest.mark.story("U521")
def test_counted_lines_follow_counted_entries(club, character):
    good = _entry(club, character, K.AWARD, "Loot")
    bad = _entry(club, character, K.ADJUSTMENT)
    line = LedgerLine.objects.create(entry=good, coins=5)
    LedgerLine.objects.create(entry=bad, coins=5)
    assert list(counted_lines()) == [line]
