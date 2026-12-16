"""Tests for the newsletter publish and correct views."""

import pytest
from django.urls import reverse

from newsletter.access import get_or_create_draft
from newsletter.models import NewsletterIssue


def _kwargs(name, nl_club, issue, nl_session):
    if name == "newsletter:archive":
        return {"club_slug": nl_club.slug}
    if name in ("newsletter:pre_edit", "newsletter:post_edit"):
        return {"club_slug": nl_club.slug, "session_pk": nl_session.pk}
    if isinstance(issue, int):
        return {"club_slug": nl_club.slug, "pk": issue}
    return {"club_slug": nl_club.slug, "pk": issue.pk}


@pytest.mark.django_db
class TestPublish:
    def test_publish_draft_issue(self, client, nl_session, nl_gm, nl_club):
        """Test that a draft issue can be published."""
        # Create a draft issue
        issue, _ = get_or_create_draft(nl_session, "post")

        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        # Publish the issue
        response = client.post(
            reverse(
                "newsletter:publish",
                kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
            ),
            data={"email_issue": "on"},  # Check the email box
        )

        # Should redirect to issue page
        assert response.status_code == 302
        assert "newsletter" in response.url and str(issue.pk) in response.url

        # Check that the issue is now published
        issue.refresh_from_db()
        assert issue.status == NewsletterIssue.Status.PUBLISHED
        assert issue.published_by == nl_gm.user
        assert issue.published_at is not None

        # Check that emailed_at is set if email was requested
        assert issue.emailed_at is not None

    def test_publish_repeat_post_redirects_to_issue(self, client, nl_session, nl_gm, nl_club):
        """Test that publishing twice redirects to the issue page."""
        # Create a draft issue
        issue, _ = get_or_create_draft(nl_session, "post")

        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        # First publish
        response = client.post(
            reverse(
                "newsletter:publish",
                kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
            ),
        )
        assert response.status_code == 302

        # Second publish should redirect to the already published issue
        response = client.post(
            reverse(
                "newsletter:publish",
                kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
            ),
        )
        assert response.status_code == 302
        assert "newsletter" in response.url and str(issue.pk) in response.url

    def test_publish_not_allowed_on_draft_without_post(self, client, nl_session, nl_gm, nl_club):
        """Test that GET requests are not allowed on publish view."""
        # Create a draft issue
        issue, _ = get_or_create_draft(nl_session, "post")

        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        response = client.get(
            reverse(
                "newsletter:publish",
                kwargs=_kwargs("newsletter:publish", nl_club, issue, nl_session),
            )
        )
        assert response.status_code == 405  # Method Not Allowed

    def test_publish_issue_not_found(self, client, nl_session, nl_gm, nl_club):
        """Test that publish view returns 404 for non-existent issue."""
        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        response = client.post(
            reverse(
                "newsletter:publish", kwargs=_kwargs("newsletter:publish", nl_club, 999, nl_session)
            ),
        )
        assert response.status_code == 404


@pytest.mark.django_db
class TestCorrect:
    def test_correct_published_issue(self, client, nl_session, nl_gm, nl_club):
        """Test that a published issue can be corrected."""
        # Create a draft issue and publish it properly using freeze
        from newsletter.document import freeze

        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)

        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        # GET the correction form
        response = client.get(
            reverse(
                "newsletter:correct",
                kwargs=_kwargs("newsletter:correct", nl_club, issue, nl_session),
            )
        )
        assert response.status_code == 200
        assert "Custom Lines" in response.content.decode()

    def test_correct_draft_issue_redirects(self, client, nl_session, nl_gm, nl_club):
        """Test that correcting a draft issue redirects to issue page."""
        # Create a draft issue
        issue, _ = get_or_create_draft(nl_session, "post")

        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        response = client.post(
            reverse(
                "newsletter:correct",
                kwargs=_kwargs("newsletter:correct", nl_club, issue, nl_session),
            ),
        )
        assert response.status_code == 302
        assert "newsletter" in response.url and str(issue.pk) in response.url

    def test_correct_invalid_post_returns_form_with_errors(
        self, client, nl_session, nl_gm, nl_club
    ):
        """Test that invalid POST data returns form with errors."""
        # Create a draft issue and publish it properly using freeze
        from newsletter.document import freeze

        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)

        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        # Submit invalid data - line over 300 chars
        long_line = "x" * 301
        response = client.post(
            reverse(
                "newsletter:correct",
                kwargs=_kwargs("newsletter:correct", nl_club, issue, nl_session),
            ),
            data={"recap": "short", "custom_lines": long_line},
        )
        assert response.status_code == 200
        assert "Custom line too long" in response.content.decode()

    def test_correct_max_20_custom_lines(self, client, nl_session, nl_gm, nl_club):
        """Test that correction enforces max 20 custom lines."""
        from newsletter.document import freeze

        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)

        # Login as GM
        user = nl_gm.user
        client.force_login(user)

        # Submit 21 custom lines
        lines = "\n".join([f"Line {i}" for i in range(21)])
        response = client.post(
            reverse(
                "newsletter:correct",
                kwargs=_kwargs("newsletter:correct", nl_club, issue, nl_session),
            ),
            data={"recap": "test", "custom_lines": lines},
        )
        assert response.status_code == 200
        assert "Maximum 20 custom lines allowed" in response.content.decode()


@pytest.fixture
def case_twin_gm(db):
    """A GM and club admin of a club whose slug differs only in case from ``test-club``."""
    from accounts.models import Club, Membership, User

    twin = Club.objects.create(name="Twin Club", slug="Test-Club")
    user = User.objects.create_user(email="twin@example.com", password="pw", display_name="Twin")
    Membership.objects.create(user=user, club=twin, is_game_master=True, is_club_admin=True)
    return user, twin


@pytest.mark.story("U483")
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["newsletter:publish", "newsletter:correct"])
def test_case_twin_club_cannot_reach_issue(client, nl_session, nl_gm, case_twin_gm, name):
    from newsletter.document import freeze

    user, twin = case_twin_gm
    issue, _ = get_or_create_draft(nl_session, "post")
    if name == "newsletter:correct":
        freeze(issue, nl_gm.user)
    before = NewsletterIssue.objects.get(pk=issue.pk)
    client.force_login(user)
    url = reverse(name, kwargs={"club_slug": twin.slug, "pk": issue.pk})
    if name == "newsletter:correct":
        assert client.get(url).status_code == 404
    response = client.post(url, data={"custom_lines": "PROBE LINE"})
    assert response.status_code == 404
    after = NewsletterIssue.objects.get(pk=issue.pk)
    assert after.status == before.status
    assert "PROBE LINE" not in str(after.__dict__)
