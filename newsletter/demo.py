"""Demo data for newsletter: one sent issue for the last session."""

from accounts.models import User
from play_sessions.models import PlaySession

from .document import freeze
from .models import NewsletterIssue


def seed(club):
    """Publish the post-session issue for Ruins of Karth. Queues no email."""
    session = PlaySession.objects.filter(club=club, title="Ruins of Karth").first()
    if session is None:
        return
    gm = User.objects.get(email="gm@example.com")
    issue, _ = NewsletterIssue.objects.get_or_create(
        club=club, session=session, kind=NewsletterIssue.Kind.POST
    )
    if issue.status != NewsletterIssue.Status.PUBLISHED:
        freeze(issue, gm)
