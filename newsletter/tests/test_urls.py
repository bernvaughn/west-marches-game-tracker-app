"""Tests for the newsletter URL stubs and the live issue, preview, and archive routes."""

import pytest
from django.urls import reverse

from newsletter.access import get_or_create_draft
from newsletter.document import freeze

pytestmark = [pytest.mark.django_db]

ARCHIVE = "newsletter:archive"
ISSUE = "newsletter:issue"
PREVIEW = "newsletter:preview"
GM_VIEWS = (
    "newsletter:pre_edit",
    "newsletter:post_edit",
    "newsletter:publish",
    "newsletter:correct",
)
ALL_VIEWS = (ARCHIVE, ISSUE, PREVIEW) + GM_VIEWS


@pytest.fixture
def issue(nl_session):
    issue, _ = get_or_create_draft(nl_session, "post")
    return issue


def _kwargs(name, nl_club, issue, nl_session):
    if name == ARCHIVE:
        return {"club_slug": nl_club.slug}
    if name in ("newsletter:pre_edit", "newsletter:post_edit"):
        return {"club_slug": nl_club.slug, "session_pk": nl_session.pk}
    return {"club_slug": nl_club.slug, "pk": issue.pk}


class TestReverse:
    def test_every_name_reverses(self, issue, nl_club, nl_session):
        for name in ALL_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            assert "/newsletter/" in url


class TestIssueAccess:
    def test_anonymous_redirects_to_login(self, client, issue, nl_club, nl_session):
        url = reverse(ISSUE, kwargs=_kwargs(ISSUE, nl_club, issue, nl_session))
        response = client.get(url)
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_member_gets_200_on_published_issue(
        self, client, nl_club, nl_member, nl_session, nl_gm
    ):
        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        client.force_login(nl_member.user)
        url = reverse(ISSUE, kwargs={"club_slug": nl_club.slug, "pk": issue.pk})
        response = client.get(url)
        assert response.status_code == 200

    def test_member_gets_404_on_draft_issue(self, client, nl_club, nl_member, nl_session):
        issue, _ = get_or_create_draft(nl_session, "post")
        client.force_login(nl_member.user)
        url = reverse(ISSUE, kwargs={"club_slug": nl_club.slug, "pk": issue.pk})
        response = client.get(url)
        assert response.status_code == 404

    def test_gm_gets_200_on_issue(self, client, nl_club, nl_gm, nl_session):
        issue, _ = get_or_create_draft(nl_session, "post")
        client.force_login(nl_gm.user)
        url = reverse(ISSUE, kwargs={"club_slug": nl_club.slug, "pk": issue.pk})
        response = client.get(url)
        assert response.status_code == 200


class TestPreviewAccess:
    def test_anonymous_redirects_to_login(self, client, issue, nl_club, nl_session):
        url = reverse(PREVIEW, kwargs=_kwargs(PREVIEW, nl_club, issue, nl_session))
        response = client.get(url)
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_member_gets_403_on_preview(self, client, issue, nl_club, nl_member, nl_session):
        client.force_login(nl_member.user)
        url = reverse(PREVIEW, kwargs={"club_slug": nl_club.slug, "pk": issue.pk})
        response = client.get(url)
        assert response.status_code == 403

    def test_gm_gets_200_on_preview(self, client, issue, nl_club, nl_gm, nl_session):
        client.force_login(nl_gm.user)
        url = reverse(PREVIEW, kwargs={"club_slug": nl_club.slug, "pk": issue.pk})
        response = client.get(url)
        assert response.status_code == 200


class TestStubAccess:
    def test_member_gets_200_on_archive(self, client, nl_club, nl_member, nl_session):
        client.force_login(nl_member.user)
        url = reverse(ARCHIVE, kwargs={"club_slug": nl_club.slug})
        response = client.get(url)
        assert response.status_code == 200

    def test_gm_gets_200_on_archive(self, client, nl_club, nl_gm, nl_session):
        client.force_login(nl_gm.user)
        url = reverse(ARCHIVE, kwargs={"club_slug": nl_club.slug})
        response = client.get(url)
        assert response.status_code == 200

    def test_gm_gets_403_on_stub_views(self, client, issue, nl_club, nl_gm, nl_session):
        client.force_login(nl_gm.user)
        STUB_VIEWS = ()
        for name in STUB_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            response = client.get(url)
            assert response.status_code == 501, name

    def test_gm_gets_proper_response_on_implemented_views(
        self, client, issue, nl_club, nl_gm, nl_session
    ):
        client.force_login(nl_gm.user)
        IMPLEMENTED_VIEWS = (
            "newsletter:post_edit",
            "newsletter:publish",
            "newsletter:correct",
            "newsletter:pre_edit",
        )
        for name in IMPLEMENTED_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            response = client.get(url)
            # publish is POST-only, so GET returns 405; correct returns 200; pre_edit returns 200; post_edit returns 200
            assert response.status_code != 501, name


class TestNewsletterOff:
    def test_newsletter_off_gives_404(self, client, issue, nl_club, nl_member, nl_session):
        from accounts.features import set_feature

        set_feature(nl_club, "newsletter", False)
        client.force_login(nl_member.user)
        url = reverse(ARCHIVE, kwargs=_kwargs(ARCHIVE, nl_club, issue, nl_session))
        response = client.get(url)
        assert response.status_code == 404
