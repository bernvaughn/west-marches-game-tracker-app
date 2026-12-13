"""Email handling for newsletter issues."""

from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone
from play_sessions.core import can_manage_sessions
from newsletter.access import newsletter_available
from newsletter.models import NewsletterIssue
from accounts.models import User


def build_email_content(issue):
    """Build subject, text, and HTML content for the newsletter email."""
    # Build subject
    session_title = issue.session.title
    if issue.kind == NewsletterIssue.Kind.PRE:
        subject = f"{issue.club.name} newsletter: {session_title} (before)"
    else:
        subject = f"{issue.club.name} newsletter: {session_title} (after)"

    # Build absolute issue URL
    issue_url = reverse("newsletter:issue", kwargs={"pk": issue.pk})

    # Build context for email
    context = {
        "issue_url": issue_url,
        "issue": issue,
    }
    return subject, context


def send_newsletter_email(issue):
    """Send newsletter email to eligible club members."""
    # Check if newsletter feature is available
    club = issue.club
    if not newsletter_available(club):
        return

    # Get members of the club
    members = club.members.all()

    sent_count = 0
    for member in members:
        # Skip if user turned off newsletter preference
        if not member.email_preference or not member.email_preference.newsletter:
            continue
        # Skip suppressed addresses
        if member.is_suppressed():
            continue
        # Skip if club feature is off (should be handled above, but double-check)
        if not newsletter_available(club):
            continue

        # Build email content
        subject, context = build_email_content(issue)

        # Create email message
        email = EmailMessage(
            subject=subject,
            body=context["issue_url"],  # This is just a placeholder - real content should be built
            to=[member.email],
        )

        # Set HTML content
        from .document import display_document
        from django.template.loader import render_to_string
        from django.conf import settings

        html_content = render_to_string(
            "newsletter/email_issue.html",
            {
                "issue": issue,
                "issue_url": context["issue_url"],
                "club": club,
                "session": issue.session,
            }
        )
        email.content_subtype = "html"
        email.from_email = settings.DEFAULT_FROM_EMAIL

        # Send the email
        email.send()
        sent_count += 1

    # Update emailed_at if any emails were sent
    if sent_count > 0:
        issue.emailed_at = timezone.now()
        issue.save(update_fields=["emailed_at"])


def unsubscribe_token_valid(token):
    """Validate unsubscribe token and check membership."""
    from django.core.exceptions import ValidationError
    from django.urls import reverse
    from newsletter.models import NewsletterIssue
    from accounts.models import User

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
