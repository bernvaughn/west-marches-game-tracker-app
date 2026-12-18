"""Change the status of a site feedback item and keep a history row."""

from django.db import transaction
from django.utils import timezone

from .models import SiteFeedback, SiteFeedbackStatusChange

MAX_LEN = 500


def _clean_link(dev_link):
    dev_link = (dev_link or "").strip()
    if not dev_link:
        return ""
    if len(dev_link) > MAX_LEN:
        raise ValueError(f"The link is longer than {MAX_LEN} characters.")
    if not dev_link.lower().startswith(("http://", "https://")):
        raise ValueError("The link must start with http:// or https://.")
    return dev_link


def change_status(feedback, status, *, note, dev_link="", user=None, token=None):
    """Set the status, write one history row and return the updated feedback."""
    if (user is None) == (token is None):
        raise ValueError("Give exactly one of user and token.")
    if status not in SiteFeedback.Status.values:
        raise ValueError(f"Status must be one of: {', '.join(SiteFeedback.Status.values)}.")
    note = (note or "").strip()
    if token is not None and not note:
        raise ValueError("A note is required.")
    if len(note) > MAX_LEN:
        raise ValueError(f"The note is longer than {MAX_LEN} characters.")
    dev_link = _clean_link(dev_link)
    with transaction.atomic():
        locked = SiteFeedback.objects.select_for_update().get(pk=feedback.pk)
        SiteFeedbackStatusChange.objects.create(
            feedback=locked,
            from_status=locked.status,
            to_status=status,
            note=note,
            dev_link=dev_link,
            changed_by=user,
            changed_by_token=token,
        )
        locked.status = status
        locked.status_note = note
        locked.dev_link = dev_link
        locked.status_changed_at = timezone.now()
        locked.status_changed_by = user
        locked.status_changed_by_token = token
        locked.save()
    return locked
