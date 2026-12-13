"""Builders for newsletter reminder emails.

This module provides functions to build email contexts for the newsletter reminder job.
"""

from django.urls import reverse

from accounts.models import Club
from newsletter.access import newsletter_available
from newsletter.notice_sent import NoticeSent
from newsletter.models import NewsletterIssue
from play_sessions.core import can_manage_sessions
from play_sessions.models import PlaySession


def build_email_context(session: PlaySession, user) -> dict:
    """Build email context for newsletter reminder.

    Args:
        session: The PlaySession instance
        user: The recipient user

    Returns:
        dict with 'subject', 'text', 'html', 'issue_url', 'club', 'session', 'issue', 'document', 'membership', 'user', 'subject', 'kind'
    """
    # Get the club and check if newsletter is available
    club = session.club
    if not newsletter_available(club):
        return {}

    # Get the post-session issue for this session
    try:
        issue = NewsletterIssue.objects.get(
            session=session, kind=NewsletterIssue.Kind.POST
        )
    except NewsletterIssue.DoesNotExist:
        return {}

    # Check if user has permission to manage sessions (GM or admin or superuser)
    if not (user.is_game_master or user.is_club_admin or user.is_superuser):
        return {}

    # Build absolute issue URL
    issue_url = reverse(
        "newsletter:issue", 
        kwargs={"club_slug": club.slug, "pk": issue.pk}
    )

    # Build subject
    subject = f"{club.name} newsletter: {session.title} (post)"

    # Build email bodies
    from newsletter.utils import get_release_cutoff
    from play_sessions.core import Coalesce

    # Get effective end of session (after ends_at or starts_at)
    effective_end = Coalesce("ends_at", "starts_at")
    cutoff = get_release_cutoff()
    
    # Check if session is within 2-14 days ago and effective end is after cutoff
    now = timezone.now()
    if not (effective_end > cutoff):
        return {}

    # Get membership for deduping
    membership = None
    for m in Membership.objects.filter(club=club):
        if m.user.id == user.id:
            membership = m
            break
    
    if not membership:
        return {}

    # Build context for email rendering
    context = {
        "club": club,
        "session": session,
        "issue": issue,
        "issue_url": issue_url,
        "document": issue.frozen if issue.frozen else issue.selection,  # simplified
        "membership": membership,
        "user": user,
        "subject": subject,
        "kind": "post",
    }
    
    return context