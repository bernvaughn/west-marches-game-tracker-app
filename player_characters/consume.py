"""Service functions for player consume (slice S3).

Admin and GM consume in ``character_adjust.py`` deliberately bypasses this
check so they can adjust a locked character's inventory.
"""

from items.leaves_behind import leftover_for
from ledger.services import Line
from player_characters.life import require_unlocked


def consume_lines(item, quantity, keep_leftover):
    """Return the ledger lines for consuming ``quantity`` of ``item``.

    When ``keep_leftover`` is true and the item leaves an empty item behind,
    a positive line for the empty item (quantity times the per-unit amount)
    is added, so one ledger entry records both sides.
    """
    lines = [Line(item=item, quantity=-quantity)]
    leftover = leftover_for(item)
    if keep_leftover and leftover is not None:
        lines.append(Line(item=leftover, quantity=quantity * item.leaves_behind_qty))
    return lines


def require_can_consume(character):
    """Raise ``InventoryLocked`` if the character's inventory is locked.

    This check applies to player-initiated consume only. Admin and GM
    consume via ``character_adjust.py`` does not call this, so it stays open.
    """
    require_unlocked(character)
