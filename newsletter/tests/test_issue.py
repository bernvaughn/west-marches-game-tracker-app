"""Tests for the newsletter issue page and preview (U300, U303, U305, U312)."""

import pytest
from django.urls import reverse

from accounts.models import Club
from newsletter.access import get_or_create_draft
from newsletter.document import freeze
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db, pytest.mark.story("U300"), pytest.mark.story("U303")]


@pytest.fixture
def issue(nl_session):
    issue, _ = get_or_create_draft(nl_session, "post")
    return issue


def _url(name, club, pk):
    return reverse(name, kwargs={"club_slug": club.slug, "pk": pk})


class TestIssueAccess:
    def test_signed_out_refused(self, client, issue, nl_club, nl_session):
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_member_gets_200_on_published_issue(
        self, client, nl_club, nl_member, nl_session, nl_gm
    ):
        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        client.force_login(nl_member.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        assert response.status_code == 200

    def test_member_gets_404_on_draft_issue(self, client, nl_club, nl_member, nl_session):
        issue, _ = get_or_create_draft(nl_session, "post")
        client.force_login(nl_member.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        assert response.status_code == 404

    def test_gm_gets_200_on_draft_issue(self, client, nl_club, nl_gm, nl_session):
        issue, _ = get_or_create_draft(nl_session, "post")
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        assert response.status_code == 200

    def test_cross_club_request_404(self, client, nl_club, nl_session, nl_gm):
        other_club = Club.objects.create(name="Other Club", slug="other-club", timezone="UTC")
        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        client.force_login(nl_gm.user)
        response = client.get(
            reverse(
                "newsletter:issue",
                kwargs={"club_slug": other_club.slug, "pk": issue.pk},
            )
        )
        assert response.status_code == 404


class TestPreviewAccess:
    def test_signed_out_refused(self, client, issue, nl_club, nl_session):
        response = client.get(_url("newsletter:preview", nl_club, issue.pk))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_member_gets_403_on_preview(self, client, issue, nl_club, nl_member, nl_session):
        client.force_login(nl_member.user)
        response = client.get(_url("newsletter:preview", nl_club, issue.pk))
        assert response.status_code == 403

    def test_gm_gets_200_on_preview(self, client, issue, nl_club, nl_gm, nl_session):
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:preview", nl_club, issue.pk))
        assert response.status_code == 200


class TestMasthead:
    def test_published_issue_masthead_has_all_four_parts(
        self, client, nl_club, nl_member, nl_session, nl_gm
    ):
        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        client.force_login(nl_member.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        html = response.content.decode()
        assert nl_club.name in html
        assert "Post-session" in html
        assert nl_session.title in html
        assert issue_date(nl_session) in html

    def test_pre_issue_masthead(self, client, nl_club, nl_gm, nl_session):
        issue, _ = get_or_create_draft(nl_session, "pre")
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        html = response.content.decode()
        assert "Pre-session" in html
        assert nl_session.title in html

    def test_preview_masthead_uses_live_session(self, client, issue, nl_club, nl_gm, nl_session):
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:preview", nl_club, issue.pk))
        html = response.content.decode()
        assert nl_session.title in html
        assert issue_date(nl_session) in html


def issue_date(session):
    from django.utils.formats import date_format

    from newsletter.core import to_club_local

    return date_format(to_club_local(session.club, session.starts_at), "DATE_FORMAT")


class TestFrozenVsLive:
    def test_published_page_renders_frozen_not_live(
        self, client, nl_club, nl_member, nl_session, nl_gm
    ):
        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        frozen_title = issue.frozen["session"]["title"]

        # Change the live session after publishing.
        nl_session.title = "Changed live title"
        nl_session.recap = "Changed live recap."
        nl_session.save()

        client.force_login(nl_member.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        html = response.content.decode()
        assert nl_session.title not in html
        assert "Changed live recap." not in html
        # The frozen title (captured at publish) is still shown.
        assert frozen_title in html


class TestPreviewLive:
    def test_preview_uses_live_document_not_snapshot(
        self, client, issue, nl_club, nl_gm, nl_session, monkeypatch
    ):
        live_doc = {
            "version": 1,
            "kind": "post",
            "session": {
                "id": nl_session.pk,
                "title": "Live preview title",
                "starts_at": nl_session.starts_at.isoformat(),
                "location": "",
                "notes": "",
            },
            "recap": "Live preview recap.",
            "sections": [],
        }
        monkeypatch.setattr("newsletter.views.issue.build_live", lambda iss: live_doc)
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:preview", nl_club, issue.pk))
        html = response.content.decode()
        assert "Live preview title" in html
        assert "Live preview recap." in html

    def test_preview_has_no_edit_controls(self, client, issue, nl_club, nl_gm, nl_session):
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:preview", nl_club, issue.pk))
        html = strip_tokens(response)
        assert "Edit" not in html
        assert "Publish" not in html
        assert "Correct" not in html


class TestIssueRouteGmActions:
    def test_draft_shows_edit_link_for_gm(self, client, nl_club, nl_gm, nl_session):
        issue, _ = get_or_create_draft(nl_session, "post")
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        html = response.content.decode()
        assert (
            reverse(
                "newsletter:post_edit",
                kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk},
            )
            in html
        )

    def test_published_shows_correct_link_for_gm(self, client, nl_club, nl_gm, nl_session):
        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        html = response.content.decode()
        assert (
            reverse(
                "newsletter:correct",
                kwargs={"club_slug": nl_club.slug, "pk": issue.pk},
            )
            in html
        )

    def test_member_sees_no_gm_actions(self, client, nl_club, nl_member, nl_session, nl_gm):
        issue, _ = get_or_create_draft(nl_session, "post")
        freeze(issue, nl_gm.user)
        client.force_login(nl_member.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        html = strip_tokens(response)
        assert "Edit" not in html
        assert "Publish" not in html
        assert "Correct" not in html


class TestNewsletterOff:
    def test_newsletter_off_gives_refusal_page(self, client, issue, nl_club, nl_member, nl_session):
        from accounts.features import set_feature

        set_feature(nl_club, "newsletter", False)
        client.force_login(nl_member.user)
        response = client.get(_url("newsletter:issue", nl_club, issue.pk))
        assert response.status_code == 404

    def test_preview_off_gives_refusal_page(self, client, issue, nl_club, nl_gm, nl_session):
        from accounts.features import set_feature

        set_feature(nl_club, "newsletter", False)
        client.force_login(nl_gm.user)
        response = client.get(_url("newsletter:preview", nl_club, issue.pk))
        assert response.status_code == 404
