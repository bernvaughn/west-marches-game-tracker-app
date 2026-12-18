from django.db import transaction
from django.utils import timezone

from accounts.models import Message

from . import notices

NOTE_MAX = 500


class DeclineError(Exception):
    """The request cannot be declined. The message is safe to show."""


def decline_request(reward_request, *, by, note):
    """Close an open reward request with a note and tell the player."""
    note = (note or "").strip()
    if not note:
        raise DeclineError("Write a note for the player.")
    if len(note) > NOTE_MAX:
        raise DeclineError(f"Keep the note to {NOTE_MAX} characters or fewer.")
    with transaction.atomic():
        message = Message.objects.select_for_update().get(pk=reward_request.message_id)
        if message.status != Message.Status.OPEN:
            raise DeclineError("This request was already answered.")
        message.status = Message.Status.CLOSED
        message.save(update_fields=["status"])
        reward_request.message = message
        reward_request.decline_note = note
        reward_request.decided_by = by
        reward_request.decided_at = timezone.now()
        reward_request.save(update_fields=["decline_note", "decided_by", "decided_at"])
        notices.notify_outcome(
            reward_request, "declined", notices.declined_text(reward_request, note)
        )
    return reward_request
