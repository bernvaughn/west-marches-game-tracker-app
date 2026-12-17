"""Decide a proposed item. The item views and the review inbox share this code."""

from accounts.plan_limits import LimitReached, require_room
from items.models import Item

from ..change_kinds.item import ChangeInvalid, clean_proposed_tags, tags_for_apply
from ..models import ProposedItem

NAME_TAKEN = "An active item with this name already exists."


class ItemDecisionError(Exception):
    """A decision was refused. ``field`` is "tags", "limit" or None."""

    def __init__(self, message, field=None):
        self.message = message
        self.field = field
        super().__init__(message)


class AlreadyDecided(ItemDecisionError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"This proposal is already {status}.")


def lock_pending(club, pk):
    """Lock a proposal of the club. Raise AlreadyDecided when it is not pending."""
    proposal = ProposedItem.objects.for_club(club).select_for_update().get(pk=pk)
    if proposal.status != ProposedItem.Status.PENDING:
        raise AlreadyDecided(proposal.status)
    return proposal


def approve_locked(club, proposal, tag_names):
    """Create the item and mark the proposal approved.

    The caller holds the lock inside an atomic block and rolls back on an error.
    """
    try:
        tags = tags_for_apply(club, tag_names)
    except ChangeInvalid as exc:
        raise ItemDecisionError(str(exc.errors.get("tags") or exc), field="tags") from exc
    try:
        require_room(club, "items")
    except LimitReached as exc:
        raise ItemDecisionError(exc.message, field="limit") from exc
    proposal.save()
    item = Item.objects.create(
        club=club,
        name=proposal.name,
        description=proposal.description,
        details=proposal.details,
        gm_details=proposal.gm_details,
        value_cp=proposal.value_cp,
    )
    item.tags.set(tags)
    proposal.approved_item = item
    proposal.status = ProposedItem.Status.APPROVED
    proposal.save()
    return proposal


def approve_as_proposed(club, pk):
    """Approve a proposal exactly as the agent wrote it (the inbox path)."""
    proposal = lock_pending(club, pk)
    if Item.objects.for_club(club).filter(retired=False, name__iexact=proposal.name).exists():
        raise ItemDecisionError(NAME_TAKEN)
    try:
        names = clean_proposed_tags(club, proposal.tags)
    except ChangeInvalid as exc:
        message = str(exc.errors.get("tags") or exc)
        raise ItemDecisionError(message.removeprefix("tags: "), field="tags") from exc
    return approve_locked(club, proposal, names)


def reject(club, pk):
    proposal = lock_pending(club, pk)
    proposal.status = ProposedItem.Status.REJECTED
    proposal.save(update_fields=["status"])
    return proposal
