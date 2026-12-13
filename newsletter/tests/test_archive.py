"""Tests for the newsletter archive (U304) and its session entry points (U312)."""

from datetime import timedelta

import pytest
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts import navigation
from accounts.features import set_feature
from accounts.models import Club, Membership, User
from newsletter.access import get_or_create_draft
from newsletter.document import freeze
from play_sessions.models import PlaySession

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U304"),
    pytest.mark.story("U312"),
]


def _make_session(club, title, cancelled=False):
    starts_at = timezone.now() - timedelta(days=2)
    return PlaySession.objects.create(
        club=club, title=title, starts_at=starts_at, cancelled=cancelled
    )


def _publish(issue, user, published_at=None):
    """Publish an issue, optionally overriding its published_at."""
    freeze(issue, user)
    if published_at is not None:
        issue.published_at = published_at
        issue.save(update_fields=["published_at"])
    return issue


def _archive_url(club):
    return reverse("newsletter:archive", kwargs={"club_slug": club.slug})


def _request(user, club):
    request = RequestFactory().get("/")
    request.user = user
    request.club = club
    request.membership = Membership.objects.filter(user=user, club=club).first()
    return request


class TestPublishedOnly:
    def test_drafts_are_hidden(self, client, nl_club, nl_session, nl_gm, nl_member):
        draft, _ = get_or_create_draft(nl_session, "post")
        published, _ = get_or_create_draft(nl_session, "pre")
        _publish(published, nl_gm.user)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        assert response.status_code == 200
        ids = [o.pk for o in response.context["page_obj"].object_list]
        assert published.pk in ids
        assert draft.pk not in ids

    def test_other_club_issues_are_hidden(self, client, nl_club, nl_session, nl_gm, nl_member):
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        other_club = Club.objects.create(name="Other Club", slug="other-club", timezone="UTC")
        other_session = _make_session(other_club, "Other club session")
        other_issue, _ = get_or_create_draft(other_session, "post")
        _publish(other_issue, nl_gm.user)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        ids = [o.pk for o in response.context["page_obj"].object_list]
        assert issue.pk in ids
        assert other_issue.pk not in ids


class TestOrdering:
    def test_newest_published_first(self, client, nl_club, nl_gm, nl_member):
        now = timezone.now()
        sessions = [_make_session(nl_club, f"Session {n}") for n in (1, 2, 3)]
        issues = []
        for session, offset in zip(sessions, (2, 1, 0), strict=False):
            issue, _ = get_or_create_draft(session, "post")
            _publish(issue, nl_gm.user, now - timedelta(days=offset))
            issues.append(issue)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        ordered = list(response.context["page_obj"].object_list)
        assert ordered == [issues[2], issues[1], issues[0]]

    def test_break_ties_by_descending_pk(self, client, nl_club, nl_gm, nl_member):
        now = timezone.now()
        sessions = [_make_session(nl_club, "Tie 1"), _make_session(nl_club, "Tie 2")]
        issues = []
        for session in sessions:
            issue, _ = get_or_create_draft(session, "post")
            _publish(issue, nl_gm.user, now)
            issues.append(issue)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        ordered = list(response.context["page_obj"].object_list)
        assert ordered == sorted(issues, key=lambda i: -i.pk)


class TestKindFilter:
    def test_kind_pre_and_post(self, client, nl_club, nl_gm, nl_member):
        pre_session = _make_session(nl_club, "Pre session")
        post_session = _make_session(nl_club, "Post session")
        pre_issue, _ = get_or_create_draft(pre_session, "pre")
        post_issue, _ = get_or_create_draft(post_session, "post")
        _publish(pre_issue, nl_gm.user)
        _publish(post_issue, nl_gm.user)

        client.force_login(nl_member.user)

        response = client.get(_archive_url(nl_club) + "?kind=pre")
        assert [o.pk for o in response.context["page_obj"].object_list] == [pre_issue.pk]

        response = client.get(_archive_url(nl_club) + "?kind=post")
        assert [o.pk for o in response.context["page_obj"].object_list] == [post_issue.pk]

    def test_unknown_kind_shows_all(self, client, nl_club, nl_gm, nl_member):
        pre_session = _make_session(nl_club, "Pre session")
        post_session = _make_session(nl_club, "Post session")
        pre_issue, _ = get_or_create_draft(pre_session, "pre")
        post_issue, _ = get_or_create_draft(post_session, "post")
        _publish(pre_issue, nl_gm.user)
        _publish(post_issue, nl_gm.user)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club) + "?kind=bogus")
        ids = sorted(o.pk for o in response.context["page_obj"].object_list)
        assert ids == sorted([pre_issue.pk, post_issue.pk])


class TestPagination:
    def test_twelve_per_page_and_second_page(self, client, nl_club, nl_gm, nl_member):
        now = timezone.now()
        issues = []
        for n in range(13):
            session = _make_session(nl_club, f"Session {n}")
            issue, _ = get_or_create_draft(session, "post")
            _publish(issue, nl_gm.user, now - timedelta(minutes=n))
            issues.append(issue)

        client.force_login(nl_member.user)

        response = client.get(_archive_url(nl_club))
        page = response.context["page_obj"]
        assert len(page.object_list) == 12
        assert page.has_next()
        assert not page.has_previous()
        assert [o.pk for o in page.object_list] == [i.pk for i in issues[:12]]

        response = client.get(_archive_url(nl_club) + "?page=2")
        page = response.context["page_obj"]
        assert len(page.object_list) == 1
        assert page.object_list[0].pk == issues[12].pk

    def test_filtered_second_page(self, client, nl_club, nl_gm, nl_member):
        now = timezone.now()
        issues = []
        for n in range(13):
            session = _make_session(nl_club, f"Pre {n}")
            issue, _ = get_or_create_draft(session, "pre")
            _publish(issue, nl_gm.user, now - timedelta(minutes=n))
            issues.append(issue)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club) + "?kind=pre&page=2")
        page = response.context["page_obj"]
        assert len(page.object_list) == 1
        assert page.object_list[0].pk == issues[12].pk
        # The selected kind is preserved in the pagination links.
        html = response.content.decode()
        assert f"?kind=pre&page={page.previous_page_number()}" in html


class TestIssueLinks:
    def test_cards_link_to_the_issue_page(self, client, nl_club, nl_session, nl_gm, nl_member):
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        assert response.status_code == 200
        expected = reverse("newsletter:issue", kwargs={"club_slug": nl_club.slug, "pk": issue.pk})
        assert expected in response.content.decode()


class TestAccess:
    def test_non_member_refused(self, client, nl_club, nl_session, nl_gm):
        outsider = User.objects.create_user("outsider@example.com", password="pw")
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        client.force_login(outsider)
        response = client.get(_archive_url(nl_club))
        assert response.status_code == 404

    def test_anonymous_redirects_to_login(self, client, nl_club, nl_session, nl_gm):
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        response = client.get(_archive_url(nl_club))
        assert response.status_code == 302
        assert response.url.startswith("/accounts/login/")

    def test_newsletter_off_gives_404(self, client, nl_club, nl_session, nl_gm, nl_member):
        set_feature(nl_club, "newsletter", False)
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        client.force_login(nl_member.user)
        response = client.get(_archive_url(nl_club))
        assert response.status_code == 404


class TestMenu:
    def test_side_menu_link_present_not_top_bar(self, client, nl_club, nl_member, nl_session):
        client.force_login(nl_member.user)
        client.get(reverse("club_home", args=[nl_club.slug]))

        request = _request(nl_member.user, nl_club)
        nav = navigation.entries_for(request)
        archive_url = _archive_url(nl_club)
        assert archive_url in [link.url for link in nav["sessions"]]
        assert archive_url not in [link.url for link in nav["primary"]]

    def test_link_hidden_when_newsletter_off(self, client, nl_club, nl_member):
        set_feature(nl_club, "newsletter", False)
        request = _request(nl_member.user, nl_club)
        nav = navigation.entries_for(request)
        assert _archive_url(nl_club) not in [link.url for link in nav["sessions"]]

    def test_superuser_sees_link_without_membership(self, client, nl_club, nl_session, nl_gm):
        superuser = User.objects.create_superuser(
            "su@example.com", password="pw", display_name="SU"
        )
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        client.force_login(superuser)
        response = client.get(_archive_url(nl_club))
        assert response.status_code == 200

        request = _request(superuser, nl_club)
        nav = navigation.entries_for(request)
        assert _archive_url(nl_club) in [link.url for link in nav["sessions"]]


class TestSessionSection:
    def _detail_url(self, session):
        return reverse(
            "play_sessions:session_detail",
            kwargs={"club_slug": session.club.slug, "pk": session.pk},
        )

    def test_gm_sees_section(self, client, nl_club, nl_session, nl_gm):
        self.club = nl_club
        self.session = nl_session
        pre_issue, _ = get_or_create_draft(nl_session, "pre")
        post_issue, _ = get_or_create_draft(nl_session, "post")
        _publish(pre_issue, nl_gm.user)
        # post stays a draft: no reader link for it.

        client.force_login(nl_gm.user)
        response = client.get(self._detail_url(nl_session))
        assert response.status_code == 200
        html = response.content.decode()
        assert "Newsletter" in html
        assert (
            reverse(
                "newsletter:pre_edit",
                kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk},
            )
            in html
        )
        assert (
            reverse(
                "newsletter:post_edit",
                kwargs={"club_slug": nl_club.slug, "session_pk": nl_session.pk},
            )
            in html
        )
        assert (
            reverse("newsletter:issue", kwargs={"club_slug": nl_club.slug, "pk": pre_issue.pk})
            in html
        )
        assert (
            reverse("newsletter:issue", kwargs={"club_slug": nl_club.slug, "pk": post_issue.pk})
            not in html
        )

    def test_club_admin_sees_section(self, client, nl_club, nl_session, nl_gm):
        admin_user = User.objects.create_user("admin@example.com", password="pw")
        Membership.objects.create(user=admin_user, club=nl_club, is_club_admin=True)
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        client.force_login(admin_user)
        response = client.get(self._detail_url(nl_session))
        assert response.status_code == 200
        assert "Newsletter" in response.content.decode()

    def test_site_admin_sees_section(self, client, nl_club, nl_session, nl_gm):
        superuser = User.objects.create_superuser(
            "su2@example.com", password="pw", display_name="SU2"
        )
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        client.force_login(superuser)
        response = client.get(self._detail_url(nl_session))
        assert response.status_code == 200
        assert "Newsletter" in response.content.decode()

    def test_player_does_not_see_section(self, client, nl_club, nl_session, nl_gm):
        player_user = User.objects.create_user("player@example.com", password="pw")
        Membership.objects.create(user=player_user, club=nl_club)
        issue, _ = get_or_create_draft(nl_session, "post")
        _publish(issue, nl_gm.user)

        client.force_login(player_user)
        response = client.get(self._detail_url(nl_session))
        assert response.status_code == 200
        assert 'id="section-newsletter"' not in response.content.decode()

    def test_cancelled_session_hides_section(self, client, nl_club, nl_gm):
        cancelled = _make_session(nl_club, "Cancelled", cancelled=True)

        client.force_login(nl_gm.user)
        response = client.get(self._detail_url(cancelled))
        assert response.status_code == 200
        assert 'id="section-newsletter"' not in response.content.decode()
