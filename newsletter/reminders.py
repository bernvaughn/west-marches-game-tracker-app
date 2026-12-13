"""Newsletter reminder job.

This module contains the `send_newsletter_reminders` function that is registered
as a periodic job. It sends reminder emails to eligible club GMs and admins
about unpublished post-session issues.
"""

from datetime import timedelta

from django.utils import timezone

from accounts.models import Membership
from newsletter.access import newsletter_available
from mail.models import NoticeSent
from newsletter.models import NewsletterIssue  # Import NewsletterIssue
from newsletter.utils import get_release_cutoff
from play_sessions.models import PlaySession


# Debug: Print available names to see what's imported
import sys
print("Imports in newsletter.reminders:")
for name, module in sys.modules.items():
    if hasattr(module, '__name__') and 'newsletter' in module.__name__:
        print(f"  {name}: {module.__name__}")

def send_newsletter_reminders():
    """Send reminder emails for unpublished post-session issues.

    Eligibility criteria:
    - Club feature flag `newsletter` is on
    - Club feature flag `sessions` is on
    - Session is within 2-14 days ago (inclusive of 2, exclusive of 14)
    - Effective end of session (after `ends_at` or `starts_at`) is after release cutoff
    - Session is not cancelled
    - Post-session issue exists for the session and is not published
    - Recipient is a club member with GM or admin role (including superusers)
    - Recipient has newsletter enabled
    - No reminder already sent for this recipient/session pair

    The function deduplicates using `NoticeSent` with key = str(session.pk) + recipient.user_id.
    """
    # Get the release cutoff once per run
    cutoff = get_release_cutoff()

    # Get all sessions that are within the 2-14 day window
    now = timezone.now()
    sessions = (
        PlaySession.objects.filter(
            cancelled=False,
            ends_at__gte=cutoff - timedelta(days=14),  # ensure ends_at is after cutoff - 14 days
            starts_at__lte=cutoff - timedelta(days=2),  # ensure starts_at is before cutoff - 2 days
        )
        .exclude(issue__status=NewsletterIssue.Status.PUBLISHED)  # skip if post issue already published
        .select_related("club", "session")  # adjust as needed
    )

    # Get eligible recipients: GMs and admins who are club members
    eligible_users = set()
    for session in sessions:
        club = session.club
        if not newsletter_available(club):
            continue
        for membership in Membership.objects.filter(club=club):
            user = membership.user
            if user.is_authenticated and (
                user.is_game_master or user.is_club_admin or user.is_superuser
            ):
                # Check newsletter preference
                newsletter_pref = membership.email_preferences.filter(
                    kind="newsletter"
                ).first()
                if newsletter_pref and newsletter_pref.enabled:
                    eligible_users.add(user)

    # Deduplicate using NoticeSent
    sent_count = 0
    for user in eligible_users:
        key = f"{session.pk}:{user.id}"  # unique key per session and recipient
        if NoticeSent.objects.filter(
            kind="newsletter_reminder", 
            key=key, 
            user=user
        ).exists():
            continue  # already sent, skip

        # Build email context
        from newsletter.builders_reminder import build_email_context
        context = build_email_context(session, user)
        subject, text, html = context["subject"], context["text"], context["html"]

        # Queue the email
        from mail.models import EmailMessage
        from mail.service import queue_email
        from newsletter.models import NewsletterIssue

        # Find the post-session issue for this session
        try:
            issue = NewsletterIssue.objects.get(
                session=session, kind=NewsletterIssue.Kind.POST
            )
        except NewsletterIssue.DoesNotExist:
            continue  # no post issue, skip

        # Queue the email
        result = queue_email(
            kind=EmailMessage.Kind.NEWSLETTER_REMINDER,
            to=user.email,
            club=issue.club,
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
from mail.jobs import register_job
register_job("send_newsletter_reminders", send_newsletter_reminders)