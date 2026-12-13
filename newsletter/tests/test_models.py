"""Tests for the NewsletterIssue model and its constraints."""

from datetime import timedelta

import pytest
from django.db import IntegrityError
from django.utils import timezone

from accounts.models import Club
from newsletter.access import get_or_create_draft
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db]


class TestNewsletterIssueConstraints:
    def test_unique_session_kind(self, nl_session):
        """Same session and kind cannot be created twice."""
        issue, created = get_or_create_draft(nl_session, "post")
        assert created is True
        same_issue, created_again = get_or_create_draft(nl_session, "post")
        assert created_again is False
        assert same_issue.pk == issue.pk

        # A direct duplicate create hits the unique constraint.
        with pytest.raises(IntegrityError):
            NewsletterIssue.objects.create(
                club=nl_session.club,
                session=nl_session,
                kind="post",
            )

    def test_same_session_holds_both_kinds(self, nl_session):
        """A session may hold both a pre and a post issue."""
        pre_issue, _ = get_or_create_draft(nl_session, "pre")
        post_issue, _ = get_or_create_draft(nl_session, "post")
        assert pre_issue.kind == "pre"
        assert post_issue.kind == "post"
        assert pre_issue.pk != post_issue.pk

    def test_cascade_on_session_delete(self, nl_session):
        """Deleting the session deletes its issues."""
        issue, _ = get_or_create_draft(nl_session, "post")
        issue_pk = issue.pk
        nl_session.delete()
        assert not NewsletterIssue.objects.filter(pk=issue_pk).exists()

    def test_for_club_scopes(self, nl_club, nl_session):
        """for_club returns only that club's issues."""
        get_or_create_draft(nl_session, "post")

        other_club = Club.objects.create(name="Other", slug="other-club", timezone="UTC")
        other_session = PlaySession.objects.create(
            club=other_club,
            title="Other session",
            starts_at=timezone.now() - timedelta(days=1),
            cancelled=False,
        )
        get_or_create_draft(other_session, "post")

        assert list(NewsletterIssue.objects.for_club(nl_club).values_list("pk", flat=True)) == [
            nl_session.newsletter_issues.get().pk
        ]
        assert NewsletterIssue.objects.for_club(other_club).count() == 1

    def test_defaults(self, nl_session):
        """A new issue defaults to draft with the empty selection shape."""
        issue, _ = get_or_create_draft(nl_session, "pre")
        assert issue.status == NewsletterIssue.Status.DRAFT
        assert issue.selection == {"dropped": [], "custom": []}
        assert issue.frozen is None
        assert issue.published_at is None
        assert issue.published_by is None
        assert issue.emailed_at is None
