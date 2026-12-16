"""Email both owners when a club transfer is accepted or declined, and log it."""

import logging

from django.db import IntegrityError

from accounts.models import ClubTransfer
from accounts.transfers import transfer_decided, transfer_offered
from mail.builders import render_email
from mail.models import EmailMessage
from mail.service import queue_email

logger = logging.getLogger(__name__)

NOTIFY = (ClubTransfer.Status.ACCEPTED, ClubTransfer.Status.DECLINED)


def _log(transfer):
    logger.info(
        "club transfer %s: id=%s club=%s from=%s to=%s offered_by=%s",
        transfer.status,
        transfer.pk,
        transfer.club_slug,
        transfer.from_owner_id,
        transfer.to_owner_id,
        transfer.created_by_id,
    )


def _on_offered(sender, transfer, **kwargs):
    _log(transfer)


def _on_decided(sender, transfer, **kwargs):
    _log(transfer)
    if transfer.status not in NOTIFY:
        return
    accepted = transfer.status == ClubTransfer.Status.ACCEPTED
    subject = f"{transfer.club_name}: transfer {'accepted' if accepted else 'declined'}"
    for user, is_new_owner in ((transfer.from_owner, False), (transfer.to_owner, True)):
        context = {
            "subject": subject,
            "transfer": transfer,
            "accepted": accepted,
            "is_new_owner": is_new_owner,
        }
        _, text, html = render_email("club_transfer", "club_transfer", context, None)
        try:
            queue_email(
                kind=EmailMessage.Kind.CLUB_TRANSFER,
                to=user.email,
                club=None,
                subject=subject,
                text=text,
                html=html,
                user=user,
            )
        except IntegrityError:
            # The transfer has already happened; a notice must not turn it into an error page.
            logger.exception("club transfer notice not queued: id=%s", transfer.pk)


def register():
    transfer_offered.connect(_on_offered, dispatch_uid="mail_club_transfer_offered")
    transfer_decided.connect(_on_decided, dispatch_uid="mail_club_transfer_decided")
