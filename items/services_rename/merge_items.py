"""Merge items logic for the rename service."""

from collections.abc import Callable

from accounts.models import Club
from items.models import Item
from items.services import delete_or_retire
from items.services_rename.helpers import _net_by_character
from items.services_rename.repoint import _repoint_fk
from items.services_rename.report import Refusal
from ledger.models import LedgerEntry
from ledger.services import Line, record_many
from player_characters.models import Character


def _merge_items(club: Club, source: Item, target: Item, log: Callable[[str], None]) -> list[str]:
    """Merge source into target (target has lower ID).

    Returns list of merge report lines.
    """
    report_lines = []

    # 1. Compute holder nets for source
    source_nets = _net_by_character(source)
    _net_by_character(target)

    # Check for negative nets in source
    negative_holders = [cid for cid, net in source_nets.items() if net < 0]
    if negative_holders:
        names = ", ".join(
            Character.objects.filter(pk__in=negative_holders).values_list("name", flat=True)
        )
        raise Refusal(f'"{source.name}": negative net total for holders: {names}.')

    # 2. Prepare ledger entries for holders with net > 0
    specs = []
    note = f'Merged "{source.name}" into "{target.name}"'
    for char_id, net in sorted(source_nets.items()):
        if net <= 0:
            continue
        character = Character.objects.get(pk=char_id)
        specs.append(
            dict(
                character=character,
                kind=LedgerEntry.Kind.ADJUSTMENT,
                lines=[Line(item=source, quantity=-net), Line(item=target, quantity=net)],
                note=note,
                actor=None,
            )
        )

    # 3. Repoint all FKs
    _repoint_fk(source, target, log)

    # 4. Record ledger entries
    if specs:
        record_many(specs)

    # 4b. Copy the source's tags to the target (club-filtered), before the source
    # is deleted or retired. The target ends up with the union of both items' tags.
    source_tags = list(source.tags.filter(club=club))
    if source_tags:
        target.tags.add(*source_tags)
        log(f'    Added {len(source_tags)} tag(s) from "{source.name}" to "{target.name}"')

    # 5. Delete or retire source
    deleted = delete_or_retire(source)
    if deleted:
        log(f'    Deleted source item "{source.name}" (pk={source.pk})')
    else:
        log(f'    Retired source item "{source.name}" (pk={source.pk})')

    report_lines.append(f"{source.name} -> {target.name}")
    return report_lines
