import pytest

from newsletter.models import NewsletterIssue
from newsletter.services import freeze
from play_sessions.models import PlaySession
from accounts.tests.test_seed_demo import MODELS as ACCOUNTS_MODELS
from accounts.tests.test_seed_demo import seed as accounts_seed
from play_sessions.demo import seed_wrapup


@pytest.mark.story("U625")
def test_newsletter_demo_rows():
    club = accounts_seed(seed_demo=True)
    seed_wrapup(club)  # ensure wrap-up exists
    seed(club)

    # Issue should exist and be frozen
    issue = NewsletterIssue.objects.get(club=club, session__name="Ruins of Karth")
    assert issue.frozen_at is not None


@pytest.mark.story("U626")
def test_newsletter_second_seed_no_change():
    club = accounts_seed(seed_demo=True)
    initial_count = NewsletterIssue.objects.filter(club=club).count()
    seed(club)
    final_count = NewsletterIssue.objects.filter(club=club).count()
    assert initial_count == final_count