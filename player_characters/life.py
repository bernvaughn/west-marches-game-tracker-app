"""Central guards and services for character death and archive state.

All buy/downtime/quest/claim call these. They check state only.
Permissions (owner/GM/admin/24-hour undo) live in the views.

Inventory lock:
- ``inventory_lock_reason(character)`` returns a user-facing lock reason or ''
- ``inventory_lock_url(character)`` returns the next open step URL or ''
- ``InventoryLocked(LifeError)`` carries ``.url``
- ``require_unlocked(character)`` raises ``InventoryLocked`` when locked
- ``buy_block_reason`` / ``sell_block_reason`` call the lock after life-state
  reasons. Dead and archived characters cannot sell; ``mark_dead`` and
  ``archive`` close the stall and clear junk marks
- ``act_block_reason`` / ``can_act`` stay life-only so claims, map, choices
  and downtime remain unlocked
"""

from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from accounts.plan_limits import require_room
from play_sessions.core import club_today
from player_characters.models import Character, CharacterStatusChange


class LifeError(Exception):
    """Raised when a character cannot act due to death/archive state."""

    pass


class InventoryLocked(LifeError):
    """Raised when a character's inventory is locked until starting items are claimed.

    Carries a user-facing message and a URL to the next open claim step.
    """

    def __init__(self, message: str, url: str = ""):
        super().__init__(message)
        self.url = url


# ---------------------------------------------------------------------------
# Life-state block reasons (archived / dead)
# ---------------------------------------------------------------------------


def _life_block_reason(character):
    """Return a user-facing life-state block reason, or '' if none.

    Order: archived first, then dead. Dead or archived reasons win over the
    inventory lock.
    """
    if character is None:
        return ""
    if character.is_archived:
        return f"{character.name} is archived"
    if character.is_dead:
        return f"{character.name} died on {date_format(character.died_on, 'DATE_FORMAT')}"
    return ""


# ---------------------------------------------------------------------------
# Inventory lock
# ---------------------------------------------------------------------------


def inventory_lock_reason(character):
    """Return the inventory lock reason text, or '' if not locked.

    Returns '' for None, for a finished claim, or when nothing is there to
    claim. Otherwise names the next open step (regular or magic).
    """
    if character is None:
        return ""
    from starting_equipment.lock import open_step, starting_items_done

    if starting_items_done(character):
        return ""

    step = open_step(character)
    if step == "magic":
        return f"{character.name} cannot trade yet. Claim your magic starting items first."
    return f"{character.name} cannot trade yet. Claim your starting equipment first."


def inventory_lock_url(character):
    """Return the URL of the next open starting step, or '' if unlocked."""
    if character is None:
        return ""
    from starting_equipment.lock import open_step

    step = open_step(character)
    if step is None:
        return ""
    club_slug = character.club.slug
    if step == "regular":
        return reverse("characters:detail", args=[club_slug, character.pk])
    return reverse("starting_equipment:magic_step", args=[club_slug, character.pk])


def require_unlocked(character):
    """Raise ``InventoryLocked`` if the character's inventory is locked."""
    from starting_equipment.lock import starting_items_done

    if character is None or starting_items_done(character):
        return
    reason = inventory_lock_reason(character)
    url = inventory_lock_url(character)
    raise InventoryLocked(reason, url)


# ---------------------------------------------------------------------------
# Buy / sell block reasons (life state + lock)
# ---------------------------------------------------------------------------


def buy_block_reason(character):
    """Return a user-facing reason why the character cannot buy, or '' if allowed."""
    if character is None:
        return ""
    reason = _life_block_reason(character)
    if reason:
        return reason
    return inventory_lock_reason(character)


def sell_block_reason(character):
    """Return a user-facing reason why the character cannot sell, or '' if allowed."""
    if character is None:
        return ""
    reason = _life_block_reason(character)
    if reason:
        return reason
    return inventory_lock_reason(character)


# ---------------------------------------------------------------------------
# Can functions
# ---------------------------------------------------------------------------


def can_buy(character):
    """Can this character buy? Living, not archived, and starting items claimed."""
    if character is None:
        return False
    return not buy_block_reason(character)


def can_sell(character):
    """Can this character sell? Living, not archived, and starting items claimed."""
    if character is None:
        return False
    return not sell_block_reason(character)


def can_act(character):
    """Can this character act (buy/downtime/quest/claim)? Life state only."""
    return character is not None and not character.is_dead and not character.is_archived


def act_block_reason(character):
    """Reason text for why the character cannot act. Life state only."""
    return _life_block_reason(character)


# ---------------------------------------------------------------------------
# Require functions
# ---------------------------------------------------------------------------


def require_can_buy(character):
    """Raise ``LifeError`` if life-state blocks buying, ``InventoryLocked`` if locked."""
    reason = _life_block_reason(character)
    if reason:
        raise LifeError(reason)
    require_unlocked(character)


def require_can_sell(character):
    """Raise ``LifeError`` if archived or dead, ``InventoryLocked`` if locked."""
    if character is None:
        return
    reason = _life_block_reason(character)
    if reason:
        raise LifeError(reason)
    require_unlocked(character)


def require_can_act(character):
    """Raise ``LifeError`` if the character cannot act."""
    reason = act_block_reason(character)
    if reason:
        raise LifeError(reason)


# ---------------------------------------------------------------------------
# Service functions
# ---------------------------------------------------------------------------


def _apply(character, *, kind, by, note, _check, clear_junk=False, **changes):
    """Apply `changes` to the locked row, write one history row, refresh `character`.

    The caller's instance is updated in place, so it is current after the call.
    """
    with transaction.atomic():
        locked = (
            Character.objects.select_for_update(of=("self",))
            .select_related("club")
            .get(pk=character.pk)
        )
        today = club_today(locked.club)
        status_date = today
        if kind == CharacterStatusChange.Kind.DIED:
            status_date = changes["died_on"] or today
            if status_date > today:
                raise LifeError("Death date cannot be in the future")
            changes["died_on"] = status_date
        _check(locked)
        for field, value in changes.items():
            setattr(locked, field, value)
        locked.save(update_fields=list(changes))
        if clear_junk:
            locked.junk_marks.all().delete()
        history = CharacterStatusChange.objects.create(
            character=locked,
            kind=kind,
            by=by,
            at=timezone.now(),
            note=note,
            date=status_date,
        )
    for field in changes:
        setattr(character, field, getattr(locked, field))
    return history


def mark_dead(character, *, by, died_on=None, note=""):
    """Mark a character as dead. Returns the new CharacterStatusChange row."""

    def check(c):
        if c.is_dead:
            raise LifeError(f"{c.name} is already dead")

    with transaction.atomic():
        change = _apply(
            character,
            kind=CharacterStatusChange.Kind.DIED,
            by=by,
            note=note,
            _check=check,
            clear_junk=True,
            died_on=died_on,
            death_note=note,
            shop_open=False,
        )
        if character.owner_id and (by is None or by.pk != character.owner_id):
            from player_items.notices import notify_decision

            actor = str(by) if by is not None else "A game master"
            day = date_format(change.date, "DATE_FORMAT")
            text = f"{actor} marked {character.name} as dead on {day}."
            if note:
                text += f" Note: {note.rstrip('.')}."
            text += f" Coins and gear stay with {character.name} until a game master moves them."
            notify_decision(character.owner, character, text)
    return change


def undo_death(character, *, by, note=""):
    """Undo a character's death. Returns the new CharacterStatusChange row."""

    def check(c):
        if not c.is_dead:
            raise LifeError(f"{c.name} is not dead")
        if not c.is_archived:
            require_room(c.club, "characters")

    return _apply(
        character,
        kind=CharacterStatusChange.Kind.REVIVED,
        by=by,
        note=note,
        _check=check,
        died_on=None,
        death_note="",
    )


def archive(character, *, by, note=""):
    """Archive a character. Closes their stall. Returns the new CharacterStatusChange row."""

    def check(c):
        if c.is_archived:
            raise LifeError(f"{c.name} is already archived")

    return _apply(
        character,
        kind=CharacterStatusChange.Kind.ARCHIVED,
        by=by,
        note=note,
        _check=check,
        clear_junk=True,
        archived_at=timezone.now(),
        shop_open=False,
    )


def unarchive(character, *, by, note=""):
    """Unarchive a character. Does not reopen the stall.

    Returns the new CharacterStatusChange row.
    """

    def check(c):
        if not c.is_archived:
            raise LifeError(f"{c.name} is not archived")
        if not c.is_dead:
            require_room(c.club, "characters")

    return _apply(
        character,
        kind=CharacterStatusChange.Kind.UNARCHIVED,
        by=by,
        note=note,
        _check=check,
        archived_at=None,
    )
