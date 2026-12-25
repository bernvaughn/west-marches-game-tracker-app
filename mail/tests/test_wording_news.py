"""What's new and newsletter email wording: subject, first line and text/HTML parity."""

import re
from datetime import UTC, date, datetime

import pytest

from accounts.models import Club, Membership, User
from core.whats_new import Entry
from mail.builders import render_email
from mail.builders_whats_new import build_whats_new
from mail.tests import wording
from mail.tests.wording import first_line
from newsletter import pre_content
from newsletter.builders_reminder import build_reminder_email
from newsletter.models import NewsletterIssue
from play_sessions.models import PlayerRSVP, PlaySession

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1539")]


def assert_same_words(text, html):
    """Text bullets are list items in the HTML, so compare without the bullet."""
    wording.assert_same_words(re.sub(r"(?m)^- ", "", text), html)


START = datetime(2027, 1, 8, 0, 0, tzinfo=UTC)


def _club():
    return Club.objects.create(name="Harbor Lane", slug="harbor-lane", timezone="America/New_York")


def _member(club, email="p@test.com", name="Pat"):
    user = User.objects.create_user(email=email, password="pass12345678", display_name=name)
    return Membership.objects.create(user=user, club=club)


def test_whats_new():
    club = _club()
    member = _member(club)
    found = {
        "new": [
            Entry("shop", "General Store", "x", "/", None, None),
            Entry("quest", "Rats", "x", "/", None, date(2027, 3, 5)),
            Entry("downtime", "Fishing", "x", "/", None, None),
        ],
        "ending": [Entry("quest", "Rats", "x", "/", None, date(2027, 3, 5))],
    }
    subject, text, html = build_whats_new(club, member, found)
    assert_same_words(text, html)
    assert subject == "What's new in Harbor Lane"
    assert first_line(text) == "What's new in Harbor Lane"
    assert "- New shop: General Store\n" in text
    assert "- New quest: Rats, ends " in text
    assert "- New downtime action: Fishing\n" in text
    assert "- Quest: Rats, ends" in text
    assert "See what's new:" in text
    assert "Open the Town" not in text + html
    assert "See what&#39;s new" in html or "See what&#x27;s new" in html or "See what's new" in html


def _issue(kind, **session_kwargs):
    club = _club()
    session = PlaySession.objects.create(
        club=club, title="The Sunken Vault", starts_at=START, **session_kwargs
    )
    return club, session, NewsletterIssue.objects.create(club=club, session=session, kind=kind)


def _render(club, session, issue, kind):
    document = pre_content.build(issue)
    ctx = {
        "club": club,
        "session": session,
        "kind": kind,
        "document": document,
        "issue_url": "https://example.com/issue",
        "subject": f"{club.name} newsletter: {session.title}",
    }
    text, html = render_email("newsletter", "newsletter_issue", ctx, club)[1:]
    assert_same_words(text, html)
    return text, html


def test_newsletter_before_has_no_empty_heading_or_bare_place():
    club, session, issue = _issue("pre")
    text, html = _render(club, session, issue, "pre")
    assert first_line(text) == "Harbor Lane newsletter: The Sunken Vault (before)"
    for word in ("Place", "Notes", "RSVPs: Maybe", "New quests", "Ending soon"):
        assert word not in text and word not in html
    assert "Session details" in text


def test_newsletter_after_skips_empty_sections():
    club, session, issue = _issue("post")
    ctx = {
        "club": club,
        "session": session,
        "kind": "post",
        "issue_url": "https://example.com/issue",
        "subject": "s",
        "document": {
            "recap": "We won.",
            "sections": [
                {"key": "a", "heading": "The fallen", "items": []},
                {
                    "key": "b",
                    "heading": "Loot",
                    "items": [{"key": "x", "title": "Gem", "detail": ""}],
                },
            ],
        },
    }
    text, html = render_email("newsletter", "newsletter_issue", ctx, club)[1:]
    assert_same_words(text, html)
    assert first_line(text) == "Harbor Lane newsletter: The Sunken Vault (after)"
    assert "The fallen" not in text + html
    assert "Loot" in text and "Gem" in html


def test_rsvp_never_prints_member_or_address():
    club, session, issue = _issue("pre", location="The Rusty Anchor")
    named = _member(club)
    nameless = _member(club, email="secret.person@test.com", name="")
    _member(club, email="other.person@test.com", name="")
    PlayerRSVP.objects.create(session=session, member=named, answer="yes")
    PlayerRSVP.objects.create(session=session, member=nameless, answer="yes")
    text, html = _render(club, session, issue, "pre")
    assert "- Pat" in text
    assert "- 1 more member\n" in text
    assert "- 1 more member" in text.split("RSVPs: Not answered")[1]
    for body in (text, html):
        assert "Member" not in body.replace("more member", "")
        assert "secret.person" not in body and "other.person" not in body
        assert "@test.com" not in body
    keys = {i["key"] for s in pre_content.build(issue)["sections"] for i in s["items"]}
    assert {"rsvp-more:yes", "rsvp-more:none"} <= keys
    assert "Place: The Rusty Anchor" in text


def test_more_members_plural():
    club, session, issue = _issue("pre")
    for n in range(3):
        _member(club, email=f"n{n}@test.com", name="")
    text, _ = _render(club, session, issue, "pre")
    assert "- 3 more members" in text


def test_newsletter_reminder():
    club, session, _ = _issue("post")
    subject, text, html = build_reminder_email(session)
    assert_same_words(text, html)
    assert subject == "Harbor Lane newsletter reminder: The Sunken Vault"
    assert first_line(text)
