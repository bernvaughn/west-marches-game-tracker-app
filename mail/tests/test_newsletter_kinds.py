"""Tests for the newsletter mail kinds added to the shared contract.

Covers:
- The feature gate maps newsletter_reminder and newsletter to the newsletter feature.
- EmailMessage.Kind, EmailPreference.Kind and NoticeSent.Kind expose the new values.
- NoticeSent accepts a 19-char kind (newsletter_reminder) in the DB after the max_length change.
"""

import pytest

from accounts.features import set_feature
from accounts.models import Club
from mail.feature_gate import blocked_feature, pref_blocked_feature
from mail.models import EmailMessage, EmailPreference, NoticeSent

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def club(db):
    return Club.objects.create(name="Test Club", slug="test-club", timezone="UTC")


@pytest.fixture
def club_off(db):
    """Club with all nine features off."""
    club = Club.objects.create(name="Club Off", slug="club-off", timezone="UTC")
    for key in (
        "shops",
        "quests",
        "downtime",
        "map",
        "sessions",
        "stats",
        "newsletter",
        "pets",
        "graveyard",
    ):
        set_feature(club, key, False)
    club.refresh_from_db()
    return club


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(
        "test@example.com", password="pass12345678", display_name="Test User"
    )


class TestNewsletterKindsGate:
    def test_newsletter_reminder_blocked_when_newsletter_off(self, club_off):
        assert blocked_feature("newsletter_reminder", club_off) == "newsletter"

    def test_newsletter_pref_blocked_when_newsletter_off(self, club_off):
        assert pref_blocked_feature("newsletter", club_off) == "newsletter"

    def test_not_blocked_when_newsletter_on(self, club):
        assert blocked_feature("newsletter_reminder", club) is None
        assert pref_blocked_feature("newsletter", club) is None

    def test_club_none_never_blocked(self, club_off):
        assert blocked_feature("newsletter_reminder", None) is None
        assert pref_blocked_feature("newsletter", None) is None


class TestNewsletterKindsEnums:
    def test_email_message_kind_has_newsletter_values(self):
        assert EmailMessage.Kind.NEWSLETTER == "newsletter"
        assert EmailMessage.Kind.NEWSLETTER_REMINDER == "newsletter_reminder"
        assert ("newsletter", "Newsletter") in EmailMessage.Kind.choices
        assert ("newsletter_reminder", "Newsletter reminder") in EmailMessage.Kind.choices

    def test_email_preference_kind_has_newsletter(self):
        assert EmailPreference.Kind.NEWSLETTER == "newsletter"
        assert ("newsletter", "Newsletter") in EmailPreference.Kind.choices

    def test_notice_sent_kind_has_newsletter_reminder(self):
        assert NoticeSent.Kind.NEWSLETTER_REMINDER == "newsletter_reminder"
        assert ("newsletter_reminder", "Newsletter reminder") in NoticeSent.Kind.choices

    def test_notice_sent_accepts_19_char_kind(self, club, user):
        notice = NoticeSent.objects.create(
            kind=NoticeSent.Kind.NEWSLETTER_REMINDER,
            key="newsletter:1",
            user=user,
        )
        notice.refresh_from_db()
        assert notice.kind == "newsletter_reminder"
        assert len(notice.kind) == 19
