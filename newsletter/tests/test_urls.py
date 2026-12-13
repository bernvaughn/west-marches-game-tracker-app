"""Tests for the newsletter URL stubs."""

import pytest
from django.urls import reverse

from newsletter.access import get_or_create_draft

pytestmark = [pytest.mark.django_db]

MEMBER_VIEWS = ("newsletter:archive", "newsletter:issue")
GM_VIEWS = (
    "newsletter:preview",
    "newsletter:pre_edit",
    "newsletter:post_edit",
    "newsletter:publish",
    "newsletter:correct",
)
ALL_VIEWS = MEMBER_VIEWS + GM_VIEWS


@pytest.fixture
def issue(nl_session):
    issue, _ = get_or_create_draft(nl_session, "post")
    return issue


def _kwargs(name, nl_club, issue, nl_session):
    if name == "newsletter:archive":
        return {"club_slug": nl_club.slug}
    if name in ("newsletter:pre_edit", "newsletter:post_edit"):
        return {"club_slug": nl_club.slug, "session_pk": nl_session.pk}
    return {"club_slug": nl_club.slug, "pk": issue.pk}


class TestReverse:
    def test_every_name_reverses(self, issue, nl_club, nl_session):
        for name in ALL_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            assert "/newsletter/" in url


class TestStubAccess:
    def test_anonymous_redirects_to_login(self, client, issue, nl_club, nl_member, nl_session):
        for name in ALL_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            response = client.get(url)
            assert response.status_code == 302, name
            assert response.url.startswith("/accounts/login/"), name

    def test_member_gets_403_on_gm_views(self, client, issue, nl_club, nl_member, nl_session):
        client.force_login(nl_member.user)
        for name in GM_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            response = client.get(url)
            assert response.status_code == 403, name

    def test_gm_gets_501_on_stub_views(self, client, issue, nl_club, nl_gm, nl_session):
        client.force_login(nl_gm.user)
        # These views are still stubs and should return 501
        STUB_VIEWS = (
            "newsletter:archive",
            "newsletter:issue",
            "newsletter:preview",
            "newsletter:pre_edit",
            "newsletter:post_edit",
        )
        for name in STUB_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            response = client.get(url)
            assert response.status_code == 501, name

    def test_gm_gets_proper_response_on_implemented_views(
        self, client, issue, nl_club, nl_gm, nl_session
    ):
        client.force_login(nl_gm.user)
        # These views are implemented and should not return 501
        IMPLEMENTED_VIEWS = (
            "newsletter:publish",
            "newsletter:correct",
        )
        for name in IMPLEMENTED_VIEWS:
            url = reverse(name, kwargs=_kwargs(name, nl_club, issue, nl_session))
            response = client.get(url)
            # publish is POST-only, so GET returns 405; correct returns 200
            assert response.status_code != 501, name


class TestNewsletterOff:
    def test_newsletter_off_gives_404(self, client, issue, nl_club, nl_member, nl_session):
        from accounts.features import set_feature

        set_feature(nl_club, "newsletter", False)
        client.force_login(nl_member.user)
        url = reverse(
            "newsletter:archive", kwargs=_kwargs("newsletter:archive", nl_club, issue, nl_session)
        )
        response = client.get(url)
        assert response.status_code == 404
