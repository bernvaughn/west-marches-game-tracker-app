"""One filter for ledger records that count as a real gain or spend."""

from django.db.models import Exists, OuterRef, Q

from ledger.models import LedgerEntry, LedgerLine

# Notes written by starting_equipment/services.py (_ledger_note) and starting_equipment/magic.py.
STARTING_NOTES = Q(note__startswith="Starting equipment") | Q(note="Magic starting item")


def counted_entries(queryset=None):
    entries = LedgerEntry.objects.all() if queryset is None else queryset
    return (
        entries.exclude(kind__in=[LedgerEntry.Kind.ADJUSTMENT, LedgerEntry.Kind.REVERSAL])
        .exclude(STARTING_NOTES)
        .exclude(Exists(LedgerEntry.objects.filter(reverses=OuterRef("pk"))))
    )


def counted_lines(queryset=None):
    lines = LedgerLine.objects.all() if queryset is None else queryset
    return lines.filter(entry__in=counted_entries())
