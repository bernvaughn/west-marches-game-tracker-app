"""U310 tests: newsletter toggle depends on sessions, open work counts, settings text."""

import pytest
from django.urls import resolve, reverse

from accounts.features import FEATURE_KEYS, FEATURES_BY_KEY, feature_enabled, set_feature
from accounts.models import Membership, User
from newsletter.access import get_or_create_draft
from newsletter.document import freeze
from newsletter.models import NewsletterIssue

pytestmark = [pytest.mark.django_db, pytest.mark.story("U310")]

ARCHIVE = "newsletter:archive"
ISSUE = "newsletter:issue"
SETTINGS = "accounts:club_settings"


@pytest.fixture
def nl_admin(nl_club):
    user = User.objects.create_user("nladmin@example.com", password="pw", display_name="NL Admin")
    Membership.objects.create(user=user, club=nl_club, is_club_admin=True)
    return user


@pytest.fixture
def nl_issue(nl_session):
    issue, _created = get_or_create_draft(nl_session, "post")
    return issue


def _archive_url(club):
    return reverse(ARCHIVE, kwargs={"club_slug": club.slug})


def _issue_url(club, issue):
    return reverse(ISSUE, kwargs={"club_slug": club.slug, "pk": issue.pk})


def _features_post(checked_keys, confirm=False):
    data = {"form": "features"}
    for key in checked_keys:
        data[f"feature_{key}"] = "on"
    if confirm:
        data["confirm"] = "1"
    return data


class TestRequiresRegistry:
    def test_newsletter_requires_sessions(self):
        assert FEATURES_BY_KEY["newsletter"].requires == ("sessions",)

    def test_other_features_require_nothing(self):
        for feature in FEATURES_BY_KEY.values():
            if feature.key != "newsletter":
                assert feature.requires == ()


class TestMiddlewareRefusal:
    """Newsletter URLs are refused when newsletter or sessions is off."""

    def test_sessions_off_refuses_archive_and_issue(self, client, nl_club, nl_member, nl_issue):
        set_feature(nl_club, "sessions", False)
        client.force_login(nl_member.user)
        for url in (_archive_url(nl_club), _issue_url(nl_club, nl_issue)):
            response = client.get(url)
            assert response.status_code == 404, url
            body = response.content.decode()
            assert "turned off" in body.lower()
            # The refusal page names the sessions feature
            assert "<strong>Sessions</strong>" in body

    def test_sessions_off_refuses_every_newsletter_url(
        self, client, nl_club, nl_member, nl_issue, nl_session
    ):
        set_feature(nl_club, "sessions", False)
        client.force_login(nl_member.user)
        urls = [
            _archive_url(nl_club),
            _issue_url(nl_club, nl_issue),
            reverse("newsletter:preview", kwargs={"club_slug": nl_club.slug, "pk": nl_issue.pk}),
            reverse(
                "newsletter:post_edit",
                kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk},
            ),
        ]
        for url in urls:
            response = client.get(url)
            assert response.status_code == 404, url
            assert "<strong>Sessions</strong>" in response.content.decode()

    def test_newsletter_off_refuses_archive_and_issue(self, client, nl_club, nl_member, nl_issue):
        set_feature(nl_club, "newsletter", False)
        client.force_login(nl_member.user)
        for url in (_archive_url(nl_club), _issue_url(nl_club, nl_issue)):
            response = client.get(url)
            assert response.status_code == 404, url
            assert "<strong>Newsletter</strong>" in response.content.decode()

    def test_both_off_names_newsletter_first(self, client, nl_club, nl_member, nl_issue):
        """The URL owner's switch is checked before its requirements."""
        set_feature(nl_club, "newsletter", False)
        set_feature(nl_club, "sessions", False)
        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        assert response.status_code == 404
        assert "<strong>Newsletter</strong>" in response.content.decode()

    def test_both_on_allows_archive(self, client, nl_club, nl_member, nl_issue):
        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        assert response.status_code == 200

    def test_both_on_runs_issue_view(self, client, nl_club, nl_member, nl_issue):
        """Both on: the issue URL is no longer refused by middleware.

        The middleware should allow the request through when both Newsletter
        and Sessions are on. The stub view returns 501; a real view would
        return 200. The middleware's feature_off page returns 404 with
        "turned off" content. A plain 404 means the URL didn't resolve."""
        # Verify both features are enabled (default for new clubs)
        assert feature_enabled(nl_club, "newsletter") is True
        assert feature_enabled(nl_club, "sessions") is True

        # Verify URL resolves to the correct view
        url = _issue_url(nl_club, nl_issue)
        resolver_match = resolve(url)
        assert resolver_match.view_name == "newsletter:issue"
        assert resolver_match.kwargs["pk"] == nl_issue.pk
        assert resolver_match.kwargs["club_slug"] == nl_club.slug

        client.force_login(nl_member.user)
        response = client.get(url)

        # The request should NOT be blocked by the feature middleware.
        # If blocked, we'd get a 404 with "turned off" in the content.
        # If the URL didn't resolve, we'd get a plain Django 404.
        # If the stub view runs, we get 501. If a real view runs, 200.
        content = response.content.decode()

        # Check that middleware didn't block the request
        assert response.status_code != 404 or "turned off" not in content.lower(), (
            f"Middleware blocked the request: {content[:500]}"
        )

        # Check that URL resolved (not a plain Django 404)
        assert "Not Found" not in content or response.status_code != 404, (
            f"URL not found (plain 404): {content[:500]}"
        )

        # Should be 501 (stub) or 200 (real view)
        assert response.status_code in (200, 501), (
            f"Expected 200 or 501, got {response.status_code}. Content: {content[:500]}"
        )

    def test_sessions_off_keeps_other_sessions_urls_refused(
        self, client, nl_club, nl_member, nl_issue
    ):
        """Sessions off still refuses sessions URLs as before (regression guard)."""
        set_feature(nl_club, "sessions", False)
        client.force_login(nl_member.user)
        url = reverse("play_sessions:calendar", kwargs={"club_slug": nl_club.slug})
        response = client.get(url)
        assert response.status_code == 404
        assert "<strong>Sessions</strong>" in response.content.decode()


class TestOpenWorkCounts:
    def test_no_issues_means_no_open_work(self, nl_club):
        from accounts.features_open_work import open_work_counts

        assert open_work_counts(nl_club, "newsletter") == [("No open work", 0)]

    def test_draft_and_published_counts(self, nl_club, nl_gm, nl_session):
        from accounts.features_open_work import open_work_counts

        post, _ = get_or_create_draft(nl_session, "post")
        pre, _ = get_or_create_draft(nl_session, "pre")
        freeze(post, nl_gm.user)
        pre.refresh_from_db()

        counts = open_work_counts(nl_club, "newsletter")
        assert counts == [("Draft issues", 1), ("Published issues", 1)]
        assert pre.status == NewsletterIssue.Status.DRAFT

    def test_published_counts_regardless_of_email(self, nl_club, nl_gm, nl_session):
        """A published issue that was already emailed still counts as published."""
        from django.utils import timezone

        from accounts.features_open_work import open_work_counts

        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        issue.emailed_at = timezone.now()
        issue.save(update_fields=["emailed_at"])

        counts = open_work_counts(nl_club, "newsletter")
        assert counts == [("Draft issues", 0), ("Published issues", 1)]

    def test_zero_count_shown_for_empty_status(self, nl_club, nl_gm, nl_session):
        from accounts.features_open_work import open_work_counts

        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)

        counts = open_work_counts(nl_club, "newsletter")
        assert counts == [("Draft issues", 0), ("Published issues", 1)]

    def test_other_club_issues_not_counted(self, nl_club, nl_session, other_club):
        from accounts.features_open_work import open_work_counts
        from play_sessions.models import PlaySession

        get_or_create_draft(nl_session, "post")
        other_session = PlaySession.objects.create(
            club=other_club, title="Other", starts_at=nl_session.starts_at
        )
        get_or_create_draft(other_session, "post")
        get_or_create_draft(other_session, "pre")

        counts = open_work_counts(nl_club, "newsletter")
        assert counts == [("Draft issues", 1), ("Published issues", 0)]


class TestSettingsFlow:
    """The real Features form shows shipped text, counts, and keeps data."""

    def test_features_card_shows_newsletter_note(self, client, nl_club, nl_admin):
        client.force_login(nl_admin)
        response = client.get(reverse(SETTINGS, args=[nl_club.slug]))
        assert response.status_code == 200
        body = response.content.decode()
        assert "Requires Sessions" in body
        assert "Draft and published issues are kept when off" in body
        assert FEATURES_BY_KEY["newsletter"].hides in body

    def test_confirm_step_shows_counts_and_retention_note(
        self, client, nl_club, nl_admin, nl_gm, nl_session
    ):
        draft, _ = get_or_create_draft(nl_session, "post")
        published, _ = get_or_create_draft(nl_session, "pre")
        freeze(published, nl_gm.user)

        client.force_login(nl_admin)
        url = reverse(SETTINGS, args=[nl_club.slug])
        checked = [k for k in FEATURE_KEYS if k != "newsletter"]
        response = client.post(url, _features_post(checked))
        assert response.status_code == 200
        body = response.content.decode()
        assert 'id="features-confirm"' in body
        assert "Draft issues: <strong>1</strong>" in body
        assert "Published issues: <strong>1</strong>" in body
        assert "Draft and published issues are kept" in body
        # Nothing saved yet
        nl_club.refresh_from_db()
        assert nl_club.disabled_features == []
        assert draft.status == NewsletterIssue.Status.DRAFT

    def test_off_and_on_keeps_issue_data(self, client, nl_club, nl_admin, nl_gm, nl_session):
        draft, _ = get_or_create_draft(nl_session, "post")
        draft.selection = {"dropped": ["death:12"], "custom": [{"id": "c1", "text": "Hi"}]}
        draft.save(update_fields=["selection"])
        published, _ = get_or_create_draft(nl_session, "pre")
        freeze(published, nl_gm.user)
        frozen_before = published.frozen

        client.force_login(nl_admin)
        url = reverse(SETTINGS, args=[nl_club.slug])
        checked = [k for k in FEATURE_KEYS if k != "newsletter"]

        # Turn newsletter off (confirm step saves it)
        response = client.post(url, _features_post(checked, confirm=True))
        assert response.status_code == 302
        nl_club.refresh_from_db()
        assert nl_club.disabled_features == ["newsletter"]
        # The sessions switch stays on and independent
        from accounts.features import feature_enabled

        assert feature_enabled(nl_club, "sessions") is True

        # Data is kept while off
        draft.refresh_from_db()
        published.refresh_from_db()
        assert draft.pk and published.pk
        assert draft.status == NewsletterIssue.Status.DRAFT
        assert draft.selection == {"dropped": ["death:12"], "custom": [{"id": "c1", "text": "Hi"}]}
        assert published.status == NewsletterIssue.Status.PUBLISHED
        assert published.frozen == frozen_before

        # Newsletter URLs are refused while off
        member_client = client
        archive_response = member_client.get(_archive_url(nl_club))
        assert archive_response.status_code == 404

        # Turn newsletter back on
        response = client.post(url, _features_post(FEATURE_KEYS))
        assert response.status_code == 302
        nl_club.refresh_from_db()
        assert nl_club.disabled_features == []

        # The same issues reappear
        archive_response = member_client.get(_archive_url(nl_club))
        assert archive_response.status_code == 200
        draft.refresh_from_db()
        published.refresh_from_db()
        assert draft.status == NewsletterIssue.Status.DRAFT
        assert published.status == NewsletterIssue.Status.PUBLISHED
        assert published.frozen == frozen_before
        assert NewsletterIssue.objects.for_club(nl_club).count() == 2
