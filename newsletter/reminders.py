"""Newsletter reminder job.

This module contains the `send_newsletter_reminders` function that is registered
as a periodic job. It sends reminder emails to eligible club GMs and admins
about unpublished post-session issues.
"""

from datetime import timedelta

from accounts.models import Membership
from mail.jobs import register_job
from mail.models import EmailMessage, NoticeSent
from mail.service import queue_email
from newsletter.access import newsletter_available
from newsletter.builders_reminder import build_email_context
from newsletter.models import NewsletterIssue
from newsletter.utils import get_release_cutoff
from play_sessions.models import PlaySession


def send_newsletter_reminders() -> int:
    """Send reminder emails for unpublished post-session issues.

    Eligibility criteria:
    - Club feature flag `newsletter` is on
    - Club feature flag `sessions` is on
    - Session is within 2-14 days ago (inclusive of 2, exclusive of 14)
    - Effective end of session (after `ends_at` or `starts_at`) is after
      release cutoff
    - Session is not cancelled
    - Post-session issue exists for the session and is not published
    - Recipient is a club member with GM or admin role (including superusers)
    - Recipient has newsletter enabled
    - No reminder already sent for this recipient/session pair

    The function deduplicates using `NoticeSent` with key =
    str(session.pk) + ":" + recipient.user_id.
    Returns the number of emails sent.
    """
    cutoff = get_release_cutoff()

    # Get all sessions within the 2-14 day window (effective end after
    # cutoff - 14 days, starts_at before cutoff - 2 days), not cancelled,
    # with unpublished post issue
    sessions = (
        PlaySession.objects.filter(
            cancelled=False,
            ends_at__gte=cutoff - timedelta(days=14),
            starts_at__lte=cutoff - timedelta(days=2),
        )
        .exclude(
            newsletter_issues__kind=NewsletterIssue.Kind.POST,
            newsletter_issues__status=NewsletterIssue.Status.PUBLISHED,
        )
        .select_related("club")
    )

    sent_count = 0

    for session in sessions:
        club = session.club
        if not newsletter_available(club):
            continue

        # Find the post-session issue for this session
        try:
            issue = NewsletterIssue.objects.get(
                session=session, kind=NewsletterIssue.Kind.POST
            )
        except NewsletterIssue.DoesNotExist:
            continue  # no post issue, skip

        # Check effective end is within 2-14 day window:
        # - effective end must be at or before cutoff (2 days ago) i.e.,
        #   at least 2 days old (inclusive of 2)
        # - effective end must be strictly after (cutoff - 12 days) i.e.,
        #   less than 14 days old (exclusive of 14)
        effective_end = session.ends_at or session.starts_at
        if effective_end > cutoff or effective_end <= cutoff - timedelta(days=12):
            continue

        # Get eligible recipients: club members with GM/admin role and
        # newsletter enabled
        memberships = Membership.objects.filter(club=club).select_related(
            "user"
        ).prefetch_related("email_preferences")

        for membership in memberships:
            user = membership.user
            if not user.is_authenticated:
                continue
            # Check GM/admin role on membership, or superuser
            if not (membership.is_game_master or membership.is_club_admin or user.is_superuser):
                continue

            # Check newsletter preference
            newsletter_pref = membership.email_preferences.filter(kind="newsletter").first()
            if not (newsletter_pref and newsletter_pref.enabled):
                continue

            # Deduplicate using NoticeSent
            key = f"{session.pk}:{user.id}"
            if NoticeSent.objects.filter(
                kind="newsletter_reminder", key=key, user=user
            ).exists():
                continue  # already sent, skip

            # Build email context and render
            context = build_email_context(session, user, issue)
            if not context:
                continue

            subject, text, html = context["subject"], context["text"], context["html"]

            # Queue the email
            result = queue_email(
                kind=EmailMessage.Kind.NEWSLETTER_REMINDER,
                to=user.email,
                club=club,
                subject=subject,
                text=text,
                html=html,
                user=user,
            )

            if result.status == "queued":
                # Create a NoticeSent record to dedupe
                NoticeSent.objects.create(
                    kind="newsletter_reminder",
                    key=key,
                    user=user,
                )
                sent_count += 1

    return sent_count


# Register the job with the mail app's job registry
register_job("send_newsletter_reminders", send_newsletter_reminders)
