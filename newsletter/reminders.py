"""Queue reminders for unpublished post-session newsletters."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from accounts.models import Membership
from mail.jobs import register_job
from mail.models import EmailMessage, NoticeSent
from mail.preferences import wants
from mail.service import queue_email
from newsletter.access import newsletter_available, release_cutoff
from newsletter.builders_reminder import build_reminder_email
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession


def send_newsletter_reminders() -> int:
    """Queue at most one reminder per session and eligible club member."""
    now = timezone.now()
    cutoff = release_cutoff()
    published_post = NewsletterIssue.objects.filter(
        session_id=OuterRef("pk"),
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.PUBLISHED,
    )
    sessions = (
        PlaySession.objects.alias(effective_end=Coalesce("ends_at", "starts_at"))
        .filter(
            ~Exists(published_post),
            cancelled=False,
            club__archived_at__isnull=True,
            effective_end__range=(now - timedelta(days=14), now - timedelta(days=2)),
            effective_end__gt=cutoff,
        )
        .select_related("club")
    )

    queued_count = 0
    for session in sessions.iterator():
        if not newsletter_available(session.club):
            continue
        published_any = NewsletterIssue.objects.filter(
            club=session.club, status=NewsletterIssue.Status.PUBLISHED
        )
        if not published_any.exists():
            continue

        recipients = (
            Membership.objects.current()
            .filter(club=session.club)
            .filter(Q(is_game_master=True) | Q(is_club_admin=True) | Q(user__is_superuser=True))
        )
        for membership in recipients.select_related("user"):
            if not wants(membership, "newsletter_reminder"):
                continue
            with transaction.atomic():
                claim, created = NoticeSent.objects.get_or_create(
                    kind=NoticeSent.Kind.NEWSLETTER_REMINDER,
                    key=str(session.pk),
                    user=membership.user,
                )
                if not created:
                    continue

                subject, body_text, html = build_reminder_email(session, membership)
                result = queue_email(
                    kind=EmailMessage.Kind.NEWSLETTER_REMINDER,
                    to=membership.user.email,
                    club=session.club,
                    subject=subject,
                    text=body_text,
                    html=html,
                    user=membership.user,
                )
                if result.status == "queued":
                    queued_count += 1
                else:
                    claim.delete()

    return queued_count


register_job("send_newsletter_reminders", send_newsletter_reminders)
