"""Builders for newsletter reminder emails.

This module provides functions to build email contexts for the newsletter reminder job.
"""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from mail.builders import render_email
from newsletter.access import newsletter_available, release_cutoff
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession


def build_email_context(session: PlaySession, user, issue: NewsletterIssue) -> dict:
    """Build email context for newsletter reminder.

    Args:
        session: The PlaySession instance
        user: The recipient user
        issue: The NewsletterIssue instance

    Returns:
        dict with 'subject', 'text', 'html', 'issue_url', 'club', 'session',
        'issue', 'document', 'membership', 'user', 'subject', 'kind'
        or empty dict if any check fails
    """
    # Get the club and check if newsletter is available
    club = session.club
    if not newsletter_available(club):
        return {}

    # Get membership for permission check and context
    membership = Membership.objects.filter(club=club, user=user).first()
    if not membership:
        return {}

    # Check if user has permission to manage sessions (GM or admin or superuser)
    if not (membership.is_game_master or membership.is_club_admin or user.is_superuser):
        return {}

    # Build absolute issue URL
    issue_url = reverse("newsletter:issue", kwargs={"club_slug": club.slug, "pk": issue.pk})

    # Build subject
    subject = f"{club.name} newsletter: {session.title} (post)"

    # Check if session effective end is within 2-14 day window:
    # - effective end must be at or before now - 2 days i.e., at least 2 days old
    #   (inclusive of 2)
    # - effective end must be strictly after now - 14 days i.e., less than 14 days old
    #   (exclusive of 14)
    # - effective end must be strictly after release cutoff (no backfill)
    now = timezone.now()
    cutoff = release_cutoff()

    # Get effective end of session (after ends_at or starts_at)
    effective_end = session.ends_at or session.starts_at
    # The 2-14 day window: session ended between 2 and 14 days ago
    #   effective_end <= now - 2 days means ended at least 2 days ago (inclusive)
    #   effective_end > now - 14 days means ended less than 14 days ago (exclusive)
    if effective_end > now - timedelta(days=2):
        return {}
    if effective_end <= now - timedelta(days=14):
        return {}
    if effective_end <= cutoff:
        return {}

    # Build context for email rendering
    context = {
        "club": club,
        "session": session,
        "issue": issue,
        "issue_url": issue_url,
        "document": issue.frozen if issue.frozen else issue.selection,
        "membership": membership,
        "user": user,
        "subject": subject,
        "kind": "post",
    }

    # Render email using mail's render_email (includes base context, extras, unsubscribe)
    subject, text, html = render_email(
        "newsletter_reminder",
        "newsletter_reminder/newsletter_reminder",
        context,
        club,
    )

    return {
        "subject": subject,
        "text": text,
        "html": html,
        "issue_url": issue_url,
        "club": club,
        "session": session,
        "issue": issue,
        "document": context["document"],
        "membership": membership,
        "user": user,
        "kind": "post",
    }
