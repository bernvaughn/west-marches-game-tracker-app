from newsletter.models import NewsletterIssue
from newsletter.services import freeze
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed
from play_sessions.models import PlaySession


def seed(club):
    # Get or create the session "Ruins of Karth"
    session = PlaySession.objects.get_or_create(
        club=club,
        name="Ruins of Karth",
        defaults={"duration_days": 2},
    )

    # Ensure a wrap-up exists (so we can freeze the newsletter after it)
    from play_sessions.demo import seed_wrapup
    seed_wrapup(club)

    # Create newsletter issue (not published)
    issue = NewsletterIssue.objects.get_or_create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
    )

    # Freeze the document (no email queued)
    freeze(issue, accounts_demo.gm)

    return None