import pytest
from django.core.management import call_command

from accounts.models import Club
from newsletter import demo
from newsletter.models import NewsletterIssue

pytestmark = [pytest.mark.story("U708"), pytest.mark.django_db]


def test_issue_is_seeded_once():
    call_command("seed_demo")
    issue = NewsletterIssue.objects.get()
    assert issue.status == NewsletterIssue.Status.PUBLISHED
    assert issue.frozen is not None
    assert issue.emailed_at is None
    demo.seed(Club.objects.get(slug="demo"))
    assert NewsletterIssue.objects.count() == 1
