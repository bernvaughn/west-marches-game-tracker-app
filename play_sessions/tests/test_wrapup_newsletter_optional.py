"""The wrap-up newsletter row hides until the club has published, and is optional."""

from datetime import UTC, timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from newsletter.models import NewsletterIssue
from play_sessions.hooks_wrapup import wrapup_status
from play_sessions.models import PlaySession

pytestmark = pytest.mark.django_db

HELP = "A write-up players read on the site."


@pytest.fixture
def setup():
    club = Club.objects.create(name="Opt", slug="opt", timezone="UTC")
    gm = User.objects.create_user(email="gm@opt.example", password="pw")
    Membership.objects.create(user=gm, club=club, is_game_master=True)
    start = timezone.now().astimezone(UTC) - timedelta(days=1, hours=4)
    session = PlaySession.objects.create(
        club=club, title="Done", starts_at=start, ends_at=start + timedelta(hours=3)
    )
    return club, gm, session


def _newsletter_rows(status):
    return [row for row in status["rows"] if row["key"] == "newsletter"]


@pytest.mark.story("U1303")
def test_no_row_without_a_published_issue(setup):
    club, gm, session = setup
    NewsletterIssue.objects.create(club=club, session=session, status=NewsletterIssue.Status.DRAFT)
    assert _newsletter_rows(wrapup_status(club, session)) == []


@pytest.mark.story("U1303")
@pytest.mark.parametrize("kind", [NewsletterIssue.Kind.PRE, NewsletterIssue.Kind.POST])
def test_row_shows_after_any_published_issue(setup, kind):
    club, gm, session = setup
    other = PlaySession.objects.create(
        club=club,
        title="Older",
        starts_at=session.starts_at - timedelta(days=7),
        ends_at=session.ends_at - timedelta(days=7),
    )
    NewsletterIssue.objects.create(
        club=club, session=other, kind=kind, status=NewsletterIssue.Status.PUBLISHED
    )
    rows = _newsletter_rows(wrapup_status(club, session))
    assert len(rows) == 1
    assert rows[0]["done"] is False
    assert rows[0]["optional"] is True
    assert rows[0]["help"] == HELP


@pytest.mark.story("U1304")
def test_row_never_counts_and_pages_show_optional(client, setup):
    club, gm, session = setup
    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.PRE,
        status=NewsletterIssue.Status.PUBLISHED,
    )
    status = wrapup_status(club, session)
    counted = [r for r in status["rows"] if not r.get("optional")]
    assert status["total"] == len(counted) == len(status["rows"]) - 1
    client.force_login(gm)
    detail = reverse("play_sessions:session_detail", args=[club.slug, session.pk])
    home = reverse("club_home", args=[club.slug])
    with patch("django.utils.timezone.now", return_value=timezone.now()):
        for url in (detail, home):
            html = client.get(url).content.decode()
            assert "Optional" in html
            assert HELP in html


@pytest.mark.story("U1304")
def test_done_newsletter_row_shows_done_and_still_does_not_count(setup):
    club, gm, session = setup
    NewsletterIssue.objects.create(
        club=club,
        session=session,
        kind=NewsletterIssue.Kind.POST,
        status=NewsletterIssue.Status.PUBLISHED,
    )
    status = wrapup_status(club, session)
    (row,) = _newsletter_rows(status)
    assert row["done"] is True
    assert status["done_count"] == 0
    assert status["total"] == len(status["rows"]) - 1
