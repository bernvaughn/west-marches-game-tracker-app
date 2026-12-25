"""Tests for the newsletter dashboard reminder and wrap-up row (U308, U311, P21, P26)."""

from datetime import UTC, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.dashboard_providers import get_provider
from accounts.models import Club, Membership, User
from mail.models import JobRun
from newsletter.models import NewsletterIssue
from play_sessions.hooks_wrapup import wrapup_status
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U308")]


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


def _membership(user, club):
    return Membership.objects.get(user=user, club=club)


def _provider_request(club, user, character=None):
    request = SimpleNamespace()
    request.club = club
    request.user = user
    request.membership = _membership(user, club)
    request.resolver_match = SimpleNamespace(url_name="club_home")
    if character:
        request.character = character
    return request


def _make_club_and_users():
    club = Club.objects.create(name="Test Club", slug="test-club", timezone="UTC")
    gm_user = User.objects.create_user(email="gm@test.com", password="pw", display_name="GM")
    gm = Membership.objects.create(user=gm_user, club=club, is_game_master=True)
    admin_user = User.objects.create_user(
        email="admin@test.com", password="pw", display_name="Admin"
    )
    admin = Membership.objects.create(user=admin_user, club=club, is_club_admin=True)
    player_user = User.objects.create_user(
        email="player@test.com", password="pw", display_name="Player"
    )
    player = Membership.objects.create(user=player_user, club=club)
    return club, gm, admin, player


def _make_session(club, title, starts_at, ends_at=None, cancelled=False):
    return PlaySession.objects.create(
        club=club,
        title=title,
        starts_at=starts_at,
        ends_at=ends_at,
        cancelled=cancelled,
    )


# Fixed "now" for deterministic tests: 2024-06-02 12:00 UTC.
FIXED_NOW = timezone.datetime(2024, 6, 2, 12, 0, tzinfo=UTC)


def _set_release_cutoff(dt):
    JobRun.objects.update_or_create(
        name="newsletter_reminders_since",
        defaults={"last_run_at": dt, "ok": True, "note": ""},
    )


def _eligible_session(club, days_ago=3):
    """Create a session eligible for the reminder (ended `days_ago` days before FIXED_NOW)."""
    ends_at = FIXED_NOW - timedelta(days=days_ago)
    starts_at = ends_at - timedelta(hours=4)
    return _make_session(club, f"Session {days_ago}d ago", starts_at, ends_at)


def _published_before(club):
    """Publish an old issue so the club counts as having used the newsletter."""
    ends_at = FIXED_NOW - timedelta(days=40)
    old = _make_session(club, "Old session", ends_at - timedelta(hours=4), ends_at)
    NewsletterIssue.objects.create(
        club=club,
        session=old,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.PUBLISHED,
    )


# ---------------------------------------------------------------------------
# Unit tests for latest_eligible_session (the selector logic)
# ---------------------------------------------------------------------------


@pytest.mark.story("U308")
class TestLatestEligibleSession:
    """Tests for the core selector: latest eligible session in the 2-14 day window."""

    def test_day_1_no_reminder(self, nl_club):
        """Session ended 1 day ago: not eligible (lower bound is day 2)."""
        _eligible_session(nl_club, days_ago=1)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result is None

    def test_day_2_yes_reminder(self, nl_club):
        """Session ended 2 days ago: eligible (lower bound inclusive)."""
        session = _eligible_session(nl_club, days_ago=2)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == session

    def test_day_3_yes_reminder(self, nl_club):
        """Session ended 3 days ago: eligible (within 2-14 day window)."""
        session = _eligible_session(nl_club, days_ago=3)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == session

    def test_day_14_yes_reminder(self, nl_club):
        """Session ended 14 days ago: eligible (upper bound inclusive)."""
        session = _eligible_session(nl_club, days_ago=14)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == session

    def test_day_15_no_reminder(self, nl_club):
        """Session ended 15 days ago: not eligible (upper bound is day 14)."""
        _eligible_session(nl_club, days_ago=15)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result is None

    def test_exact_cutoff_no_reminder(self, nl_club):
        """Session ended exactly at release_cutoff: not eligible (strictly after)."""
        cutoff = FIXED_NOW - timedelta(days=5)
        _make_session(
            nl_club,
            "Cutoff Session",
            starts_at=cutoff - timedelta(hours=4),
            ends_at=cutoff,
        )
        _set_release_cutoff(cutoff)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result is None

    def test_after_cutoff_yes_reminder(self, nl_club):
        """Session ended after release_cutoff: eligible."""
        cutoff = FIXED_NOW - timedelta(days=5)
        session = _make_session(
            nl_club,
            "After Cutoff Session",
            starts_at=cutoff - timedelta(hours=4),
            ends_at=cutoff + timedelta(hours=1),
        )
        _set_release_cutoff(cutoff)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == session

    def test_no_ends_at_uses_starts_at(self, nl_club):
        """Session with null ends_at uses starts_at as effective end."""
        session = _make_session(
            nl_club,
            "No End Session",
            starts_at=FIXED_NOW - timedelta(days=3),
            ends_at=None,
        )
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == session

    def test_cancelled_session_excluded(self, nl_club):
        """Cancelled sessions are never eligible."""
        _make_session(
            nl_club,
            "Cancelled Session",
            starts_at=FIXED_NOW - timedelta(days=3, hours=4),
            ends_at=FIXED_NOW - timedelta(days=3),
            cancelled=True,
        )
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result is None

    def test_published_post_issue_excludes_session(self, nl_club):
        """Session with a published post issue is not eligible."""
        session = _eligible_session(nl_club, days_ago=3)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=NewsletterIssue.Kind.POST,
            status=NewsletterIssue.Status.PUBLISHED,
        )
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result is None

    def test_draft_post_issue_does_not_exclude(self, nl_club):
        """Session with a draft post issue is still eligible."""
        session = _eligible_session(nl_club, days_ago=3)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=NewsletterIssue.Kind.POST,
            status=NewsletterIssue.Status.DRAFT,
        )
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == session

    def test_published_pre_issue_does_not_exclude(self, nl_club):
        """Session with a published pre issue is still eligible for post reminder."""
        session = _eligible_session(nl_club, days_ago=3)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=NewsletterIssue.Kind.PRE,
            status=NewsletterIssue.Status.PUBLISHED,
        )
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == session

    def test_newest_eligible_selected(self, nl_club):
        """When multiple sessions are eligible, the newest (by effective_end) wins."""
        _eligible_session(nl_club, days_ago=5)
        newer = _eligible_session(nl_club, days_ago=3)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == newer

    def test_club_scope(self, nl_club, other_club):
        """Only sessions from the given club are considered."""
        nl_session = _eligible_session(nl_club, days_ago=3)
        _make_session(
            other_club,
            "Other Club Session",
            starts_at=FIXED_NOW - timedelta(days=3, hours=4),
            ends_at=FIXED_NOW - timedelta(days=3),
        )
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            from newsletter.providers import latest_eligible_session

            result = latest_eligible_session(nl_club, FIXED_NOW)
        assert result == nl_session


# ---------------------------------------------------------------------------
# Dashboard provider tests (NewsletterDashboardProvider)
# ---------------------------------------------------------------------------


@pytest.mark.story("U308")
class TestNewsletterDashboardProvider:
    """Tests for the dashboard card provider."""

    def test_provider_attributes(self, nl_club, nl_gm):
        provider = get_provider("newsletter")
        assert provider.key == "newsletter"
        assert provider.order == 9
        assert provider.template == "newsletter/_dashboard_reminder.html"

    def test_should_show_false_when_newsletter_off(self, nl_club, nl_gm, club_features_off):
        club_features_off(nl_club, "newsletter")
        provider = get_provider("newsletter")
        request = _provider_request(nl_club, nl_gm.user)
        assert not provider.should_show(request, nl_club, None, _membership(nl_gm.user, nl_club))

    def test_should_show_false_when_sessions_off(self, nl_club, nl_gm, club_features_off):
        club_features_off(nl_club, "sessions")
        provider = get_provider("newsletter")
        request = _provider_request(nl_club, nl_gm.user)
        assert not provider.should_show(request, nl_club, None, _membership(nl_gm.user, nl_club))

    def test_should_show_false_for_player(self, nl_club, nl_gm, nl_member):
        provider = get_provider("newsletter")
        request = _provider_request(nl_club, nl_member.user)
        assert not provider.should_show(
            request, nl_club, None, _membership(nl_member.user, nl_club)
        )

    def test_should_show_true_for_gm_even_without_session(self, nl_club, nl_gm):
        """Should show for managers even when no eligible session (for HTMX refresh)."""
        provider = get_provider("newsletter")
        request = _provider_request(nl_club, nl_gm.user)
        # No sessions exist
        assert provider.should_show(request, nl_club, None, _membership(nl_gm.user, nl_club))

    def test_should_show_true_for_gm_with_eligible_session(self, nl_club, nl_gm):
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        provider = get_provider("newsletter")
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            request = _provider_request(nl_club, nl_gm.user)
            assert provider.should_show(request, nl_club, None, _membership(nl_gm.user, nl_club))

    def test_should_show_true_for_admin_with_eligible_session(self, nl_club, nl_gm):
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        provider = get_provider("newsletter")
        admin_user = User.objects.create_user(email="admin2@test.com", password="pw")
        Membership.objects.create(user=admin_user, club=nl_club, is_club_admin=True)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            request = _provider_request(nl_club, admin_user)
            assert provider.should_show(request, nl_club, None, _membership(admin_user, nl_club))

    def test_get_context_returns_session_dict(self, nl_club, nl_gm):
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        provider = get_provider("newsletter")
        owner = _membership(nl_gm.user, nl_club)
        character = Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            request = _provider_request(nl_club, nl_gm.user, character=character)
            context = provider.get_context(
                request, nl_club, character, _membership(nl_gm.user, nl_club)
            )
        assert context["session"] is not None
        assert context["session"]["title"] == "Session 3d ago"
        assert context["session"]["effective_end"] == session.ends_at or session.starts_at
        assert "edit_url" in context["session"]
        expected_url = reverse(
            "newsletter:post_edit",
            kwargs={"club_slug": nl_club.slug, "session_pk": session.pk},
        )
        assert context["session"]["edit_url"] == expected_url

    def test_get_context_returns_none_when_no_session(self, nl_club, nl_gm):
        provider = get_provider("newsletter")
        owner = _membership(nl_gm.user, nl_club)
        character = Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        request = _provider_request(nl_club, nl_gm.user, character=character)
        context = provider.get_context(
            request, nl_club, character, _membership(nl_gm.user, nl_club)
        )
        assert context["session"] is None


# ---------------------------------------------------------------------------
# Template rendering tests (full dashboard page)
# ---------------------------------------------------------------------------


@pytest.mark.story("U308")
class TestDashboardReminderRendering:
    """Tests that the reminder card renders correctly on the dashboard."""

    def test_reminder_card_on_character_dashboard(self, client, nl_club, nl_gm, nl_member):
        """GM with character sees reminder on player dashboard."""
        owner = _membership(nl_gm.user, nl_club)
        Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(reverse("accounts:player_dashboard", args=[nl_club.slug]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert 'id="dashboard-card-newsletter"' in content
        assert "Session 3d ago" in content
        assert "Write the newsletter" in content
        assert (
            reverse(
                "newsletter:post_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
            )
            in content
        )

    def test_reminder_card_on_club_home_for_gm_without_character(self, client, nl_club, nl_gm):
        """GM without character sees reminder on club home (Waiting for you)."""
        # Ensure GM has no character
        Character.objects.filter(club=nl_club, owner__user=nl_gm.user).delete()
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(reverse("club_home", args=[nl_club.slug]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "Waiting for you" in content
        assert "Newsletter due" in content
        assert (
            reverse(
                "newsletter:post_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
            )
            in content
        )

    def test_reminder_card_on_club_home_for_admin_without_character(self, client, nl_club, nl_gm):
        """Club admin without character sees reminder on club home."""
        admin_user = User.objects.create_user(email="admin3@test.com", password="pw")
        admin = Membership.objects.create(user=admin_user, club=nl_club, is_club_admin=True)
        Character.objects.filter(club=nl_club, owner=admin).delete()
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        client.force_login(admin_user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(reverse("club_home", args=[nl_club.slug]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "Newsletter due" in content

    def test_no_reminder_for_player_on_dashboard(self, client, nl_club, nl_member):
        """Player never sees newsletter reminder on dashboard."""
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        client.force_login(nl_member.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(reverse("accounts:player_dashboard", args=[nl_club.slug]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert 'id="dashboard-card-newsletter"' not in content

    def test_no_reminder_when_newsletter_feature_off(
        self, client, nl_club, nl_gm, club_features_off
    ):
        club_features_off(nl_club, "newsletter")
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        owner = _membership(nl_gm.user, nl_club)
        Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(reverse("accounts:player_dashboard", args=[nl_club.slug]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert 'id="dashboard-card-newsletter"' not in content

    def test_no_reminder_when_sessions_feature_off(self, client, nl_club, nl_gm, club_features_off):
        club_features_off(nl_club, "sessions")
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        owner = _membership(nl_gm.user, nl_club)
        Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(reverse("accounts:player_dashboard", args=[nl_club.slug]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert 'id="dashboard-card-newsletter"' not in content


# ---------------------------------------------------------------------------
# Wrap-up row tests (P21, P26)
# ---------------------------------------------------------------------------


@pytest.mark.story("P26")
class TestWrapupNewsletterRow:
    """Tests for the newsletter row in the wrap-up status."""

    def test_newsletter_row_present_when_feature_on(self, nl_club, nl_gm):
        """Newsletter row appears in wrapup_status when newsletter feature is available."""
        _published_before(nl_club)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        status = wrapup_status(nl_club, session)
        keys = [row["key"] for row in status["rows"]]
        assert "newsletter" in keys
        newsletter_row = next(row for row in status["rows"] if row["key"] == "newsletter")
        assert newsletter_row["label"] == "Newsletter published"
        assert newsletter_row["done"] is False
        assert newsletter_row["link_todo"] == "Publish post-session issue"

    def test_newsletter_row_absent_when_feature_off(self, nl_club, nl_gm, club_features_off):
        """Newsletter row is absent from wrapup_status when newsletter feature is off."""
        club_features_off(nl_club, "newsletter")
        session = _eligible_session(nl_club, days_ago=3)
        status = wrapup_status(nl_club, session)
        keys = [row["key"] for row in status["rows"]]
        assert "newsletter" not in keys

    def test_newsletter_row_done_when_published(self, nl_club, nl_gm):
        """Newsletter row shows done when post issue is published."""
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=NewsletterIssue.Kind.POST,
            status=NewsletterIssue.Status.PUBLISHED,
        )
        status = wrapup_status(nl_club, session)
        newsletter_row = next(row for row in status["rows"] if row["key"] == "newsletter")
        assert newsletter_row["done"] is True
        assert newsletter_row["link_done"] == "Edit post-session issue"

    def test_newsletter_row_not_done_when_draft(self, nl_club, nl_gm):
        """Newsletter row shows not done when post issue is draft."""
        _published_before(nl_club)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=NewsletterIssue.Kind.POST,
            status=NewsletterIssue.Status.DRAFT,
        )
        status = wrapup_status(nl_club, session)
        newsletter_row = next(row for row in status["rows"] if row["key"] == "newsletter")
        assert newsletter_row["done"] is False

    def test_newsletter_row_url_is_post_edit(self, nl_club, nl_gm):
        """Newsletter row URL points to post_edit."""
        _published_before(nl_club)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        status = wrapup_status(nl_club, session)
        newsletter_row = next(row for row in status["rows"] if row["key"] == "newsletter")
        expected_url = reverse(
            "newsletter:post_edit", kwargs={"club_slug": nl_club.slug, "session_pk": session.pk}
        )
        assert newsletter_row["url"] == expected_url

    def test_wrapup_totals_skip_newsletter(self, nl_club, nl_gm):
        """Wrap-up total leaves out the optional newsletter row."""
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        status = wrapup_status(nl_club, session)
        # attendance, recap, loot, points: the optional newsletter row does not count
        assert status["total"] == 4
        assert status["done_count"] == 0
        assert status["all_done"] is False

    def test_wrapup_all_done_when_newsletter_published(self, nl_club, nl_gm):
        """all_done is True only when all rows including newsletter are done."""
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        # Mark attendance, recap, loot as done
        owner = _membership(nl_gm.user, nl_club)
        char = Character.objects.create(club=nl_club, owner=owner, name="Hero")
        SessionAttendance.objects.create(
            session=session, character=char, played=True, confirmed_by=nl_gm.user
        )
        session.recap = "Great session!"
        session.save()
        from ledger.models import LedgerEntry
        from play_sessions import core

        session_day = core.to_club_local(nl_club, session.starts_at).date()
        LedgerEntry.objects.create(
            club=nl_club,
            character=char,
            date=session_day,
            kind=LedgerEntry.Kind.AWARD,
            created_by=nl_gm.user,
        )
        # Publish newsletter
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=NewsletterIssue.Kind.POST,
            status=NewsletterIssue.Status.PUBLISHED,
        )
        from downtime.models import DowntimePointEntry

        DowntimePointEntry.objects.create(
            character=char, delta=1, kind="award", source=f"play_session:{session.pk}"
        )
        status = wrapup_status(nl_club, session)
        assert status["done_count"] == 4
        assert status["total"] == 4
        assert status["all_done"] is True


# ---------------------------------------------------------------------------
# Integration tests: dashboard + club home + session page consistency
# ---------------------------------------------------------------------------


@pytest.mark.story("P26")
class TestWrapupIntegration:
    """Tests that wrap-up state is consistent across dashboard, club home, and session page."""

    def test_club_home_wrapup_shows_newsletter_row(self, client, nl_club, nl_gm):
        """Club home wrap-up section shows newsletter row when feature is on."""
        _published_before(nl_club)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        owner = _membership(nl_gm.user, nl_club)
        Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(reverse("club_home", args=[nl_club.slug]))
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "Newsletter published" in content
        assert "Publish post-session issue" in content

    def test_session_page_wrapup_shows_newsletter_row(self, client, nl_club, nl_gm):
        """Session page wrap-up section shows newsletter row when feature is on."""
        _published_before(nl_club)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(
                reverse(
                    "play_sessions:session_detail",
                    kwargs={"club_slug": nl_club.slug, "pk": session.pk},
                )
            )
        assert resp.status_code == 200
        content = resp.content.decode()
        assert "Newsletter published" in content
        assert "Publish post-session issue" in content

    def test_same_done_state_across_pages(self, client, nl_club, nl_gm):
        """Dashboard, club home, and session page show same newsletter done state."""
        _published_before(nl_club)
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        session = _eligible_session(nl_club, days_ago=3)
        owner = _membership(nl_gm.user, nl_club)
        Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            dash = client.get(reverse("accounts:player_dashboard", args=[nl_club.slug]))
            home = client.get(reverse("club_home", args=[nl_club.slug]))
            sess = client.get(
                reverse(
                    "play_sessions:session_detail",
                    kwargs={"club_slug": nl_club.slug, "pk": session.pk},
                )
            )
        for resp in [dash, home, sess]:
            assert resp.status_code == 200
        # Dashboard shows the provider card, club home and session page show wrapup
        dash_content = dash.content.decode()
        home_content = home.content.decode()
        sess_content = sess.content.decode()

        # Dashboard card shows reminder with "Write the newsletter" button
        assert "Write the newsletter" in dash_content
        # Club home and session page wrapup show "Publish post-session issue" when not done
        assert "Publish post-session issue" in home_content
        assert "Publish post-session issue" in sess_content
        assert "Edit post-session issue" not in home_content
        assert "Edit post-session issue" not in sess_content

        # Publish and verify wrapup shows done state
        NewsletterIssue.objects.create(
            club=nl_club,
            session=session,
            kind=NewsletterIssue.Kind.POST,
            status=NewsletterIssue.Status.PUBLISHED,
        )
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            dash = client.get(reverse("accounts:player_dashboard", args=[nl_club.slug]))
            home = client.get(reverse("club_home", args=[nl_club.slug]))
            sess = client.get(
                reverse(
                    "play_sessions:session_detail",
                    kwargs={"club_slug": nl_club.slug, "pk": session.pk},
                )
            )
        dash_content = dash.content.decode()
        home_content = home.content.decode()
        sess_content = sess.content.decode()

        # Dashboard card reminder disappears when issue is published (no eligible session)
        assert "Write the newsletter" not in dash_content
        # Club home and session page wrapup show "Edit post-session issue" when done
        assert "Edit post-session issue" in home_content
        assert "Edit post-session issue" in sess_content
        assert "Publish post-session issue" not in home_content
        assert "Publish post-session issue" not in sess_content


# ---------------------------------------------------------------------------
# HTMX partial endpoint tests
# ---------------------------------------------------------------------------


@pytest.mark.story("U308")
class TestDashboardPartial:
    """Tests for the HTMX partial endpoint."""

    def test_partial_404_when_feature_off(self, client, nl_club, nl_gm, club_features_off):
        club_features_off(nl_club, "newsletter")
        client.force_login(nl_gm.user)
        resp = client.get(reverse("accounts:dashboard_partial", args=[nl_club.slug, "newsletter"]))
        assert resp.status_code == 404

    def test_partial_404_for_player(self, client, nl_club, nl_member):
        client.force_login(nl_member.user)
        resp = client.get(reverse("accounts:dashboard_partial", args=[nl_club.slug, "newsletter"]))
        assert resp.status_code == 404

    def test_partial_404_without_character(self, client, nl_club, nl_gm):
        """Partial endpoint returns 404 when no character is selected."""
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(
                reverse("accounts:dashboard_partial", args=[nl_club.slug, "newsletter"])
            )
        assert resp.status_code == 404

    def test_partial_200_for_gm_with_session_and_character(self, client, nl_club, nl_gm):
        """Partial returns 200 when character is selected and session exists."""
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        _eligible_session(nl_club, days_ago=3)
        owner = _membership(nl_gm.user, nl_club)
        Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(
                reverse("accounts:dashboard_partial", args=[nl_club.slug, "newsletter"])
            )
        assert resp.status_code == 200
        content = resp.content.decode()
        assert 'id="dashboard-card-newsletter"' in content

    def test_partial_200_for_gm_without_session_but_with_character(self, client, nl_club, nl_gm):
        """Partial returns 200 with empty card when no eligible session but character selected."""
        _set_release_cutoff(FIXED_NOW - timedelta(days=30))
        owner = _membership(nl_gm.user, nl_club)
        Character.objects.create(club=nl_club, owner=owner, name="GM Char")
        client.force_login(nl_gm.user)
        with patch("django.utils.timezone.now", return_value=FIXED_NOW):
            resp = client.get(
                reverse("accounts:dashboard_partial", args=[nl_club.slug, "newsletter"])
            )
        assert resp.status_code == 200
        content = resp.content.decode()
        assert 'id="dashboard-card-newsletter"' in content
        # Empty state: no session content
        assert "Write the newsletter" not in content
