"""Tests for newsletter access helpers."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.features import set_feature
from accounts.models import Membership, User
from newsletter.access import (
    can_manage,
    get_or_create_draft,
    newsletter_available,
    release_cutoff,
)
from newsletter.models import NewsletterIssue
from play_sessions.models import PlaySession

pytestmark = [pytest.mark.django_db]


class TestGetOrCreateDraft:
    def test_creates_once_and_returns_same_row(self, nl_session):
        issue, created = get_or_create_draft(nl_session, "post")
        assert created is True
        assert issue.status == NewsletterIssue.Status.DRAFT
        assert issue.selection == {"dropped": [], "custom": []}
        assert issue.club_id == nl_session.club_id

        same, created_again = get_or_create_draft(nl_session, "post")
        assert created_again is False
        assert same.pk == issue.pk
        assert same.status == NewsletterIssue.Status.DRAFT

    def test_refuses_cancelled_session(self, nl_club):
        session = PlaySession.objects.create(
            club=nl_club,
            title="Cancelled",
            starts_at=timezone.now() - timedelta(days=1),
            cancelled=True,
        )
        with pytest.raises(ValueError):
            get_or_create_draft(session, "post")

    def test_refuses_bad_kind(self, nl_session):
        with pytest.raises(ValueError):
            get_or_create_draft(nl_session, "not_a_kind")

    def test_never_resets_published_issue(self, nl_session, nl_gm):
        issue, _ = get_or_create_draft(nl_session, "post")
        issue.status = NewsletterIssue.Status.PUBLISHED
        issue.published_by = nl_gm.user
        issue.save()

        same, _ = get_or_create_draft(nl_session, "post")
        same.refresh_from_db()
        assert same.status == NewsletterIssue.Status.PUBLISHED
        assert same.published_by_id == nl_gm.user_id


class TestNewsletterAvailable:
    def test_on_when_both_on(self, nl_club):
        assert newsletter_available(nl_club) is True

    def test_off_when_newsletter_off(self, nl_club):
        set_feature(nl_club, "newsletter", False)
        assert newsletter_available(nl_club) is False

    def test_off_when_sessions_off(self, nl_club):
        set_feature(nl_club, "sessions", False)
        assert newsletter_available(nl_club) is False

    def test_off_when_both_off(self, nl_club):
        set_feature(nl_club, "newsletter", False)
        set_feature(nl_club, "sessions", False)
        assert newsletter_available(nl_club) is False

    def test_club_none_is_true(self):
        assert newsletter_available(None) is True


class TestCanManage:
    def test_gm_can_manage(self, nl_gm, nl_club):
        assert can_manage(nl_gm.user, nl_club) is True

    def test_admin_can_manage(self, nl_club):
        user = User.objects.create_user("admin@example.com", password="pw", display_name="Admin")
        Membership.objects.create(user=user, club=nl_club, is_club_admin=True)
        assert can_manage(user, nl_club) is True

    def test_superuser_can_manage(self, nl_club):
        user = User.objects.create_superuser(
            "su@example.com", password="pw", display_name="Superuser"
        )
        assert can_manage(user, nl_club) is True

    def test_member_cannot_manage(self, nl_member, nl_club):
        assert can_manage(nl_member.user, nl_club) is False


class TestReleaseCutoff:
    def test_returns_migrated_row(self, nl_club, set_release_cutoff):
        dt = timezone.now() - timedelta(days=1)
        set_release_cutoff(dt)
        assert release_cutoff() == dt

    def test_creates_missing_row(self, nl_club):
        # No row exists yet.
        cutoff = release_cutoff()
        assert cutoff is not None
        from mail.models import JobRun

        assert JobRun.objects.filter(name="newsletter_reminders_since").exists()

    def test_set_release_cutoff_round_trip(self, nl_club, set_release_cutoff):
        dt = timezone.now() + timedelta(days=5)
        set_release_cutoff(dt)
        assert release_cutoff() == dt
