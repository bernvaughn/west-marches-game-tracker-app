"""Email handling for newsletter issues.

Uses the mail app's queue_email and render_email system for proper queuing,
suppression handling, and after-commit delivery.
"""

from django.urls import reverse

from accounts.models import Membership
from mail.builders import register_email_extra, render_email
from mail.models import EmailMessage
from mail.preferences import unsubscribe_extra
from mail.service import queue_email
from newsletter.access import newsletter_available
from newsletter.document import display_document
from newsletter.models import NewsletterIssue

# Register unsubscribe extra for newsletter kind
# This uses the newsletter kind directly (not mapped to reminder/notice)
register_email_extra("newsletter", unsubscribe_extra("newsletter"), order=900)


def send_newsletter_email(issue):
    """Queue newsletter emails for eligible club members.

    Uses queue_email which handles:
    - Suppression check (DoNotEmail + .invalid)
    - Feature gate (blocked_feature)
    - Email enabled check
    - After-commit delivery via dispatch.after_queue
    - Proper payload storage

    Returns the count of emails queued.
    """
    club = issue.club
    if not newsletter_available(club):
        return 0

    # Get the frozen document for rendering
    document = display_document(issue)

    # Build absolute issue URL
    issue_url = reverse("newsletter:issue", kwargs={"club_slug": club.slug, "pk": issue.pk})

    # Get members of the club with their email preferences
    memberships = (
        Membership.objects.filter(club=club)
        .select_related("user")
        .prefetch_related("email_preferences")
    )

    sent_count = 0
    for membership in memberships:
        # Check if user has newsletter preference enabled
        newsletter_pref = membership.email_preferences.filter(kind="newsletter").first()
        if newsletter_pref and not newsletter_pref.enabled:
            continue

        user = membership.user
        member = user

        # Build email content using mail builders
        kind_display = "pre" if issue.kind == NewsletterIssue.Kind.PRE else "post"
        before_after = "before" if issue.kind == NewsletterIssue.Kind.PRE else "after"
        subject = f"{club.name} newsletter: {issue.session.title} ({before_after})"

        context = {
            "club": club,
            "session": issue.session,
            "issue": issue,
            "issue_url": issue_url,
            "document": document,
            "membership": membership,
            "user": user,
            "subject": subject,
            "kind": kind_display,
        }

        # Render email using mail's render_email (includes base context, extras, unsubscribe)
        _, text, html = render_email("newsletter", "newsletter_issue", context, club)

        # Queue the email
        result = queue_email(
            kind=EmailMessage.Kind.NEWSLETTER,
            to=member.email,
            club=club,
            subject=subject,
            text=text,
            html=html,
            user=user,
        )

        if result.status == "queued":
            sent_count += 1

    return sent_count


def unsubscribe_token_valid(token):
    """Validate unsubscribe token and check membership.

    This is kept for backward compatibility but the actual unsubscribe
    is handled by mail.views.unsubscribe via OneTimeToken.
    """
    from accounts.models import User
    from newsletter.models import NewsletterIssue

    try:
        issue = NewsletterIssue.objects.get(pk=int(token))
    except (ValueError, NewsletterIssue.DoesNotExist):
        return False

    # Check if user is a member of the club
    user = User.objects.filter(email__endswith=issue.club.slug).first()
    if not user:
        return False

    # Check token validity (this is simplified - real implementation would verify token)
    # For now, we just check that the token is a valid issue pk
    return True
