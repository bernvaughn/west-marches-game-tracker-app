"""Service functions for player consume (slice S3).

Admin and GM consume in ``character_adjust.py`` deliberately bypasses this
check so they can adjust a locked character's inventory.
"""

from player_characters.life import InventoryLocked, require_unlocked


def require_can_consume(character):
    """Raise ``InventoryLocked`` if the character's inventory is locked.

    This check applies to player-initiated consume only. Admin and GM
    consume via ``character_adjust.py`` does not call this, so it stays open.
    """
    require_unlocked(character)