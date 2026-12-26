"""Every email kind names the club, says the same in text and HTML, and has no empty parts."""

import re

import pytest

from mail.tests.test_every_email import CASES, world  # noqa: F401
from mail.tests.wording import assert_same_words, first_line

pytestmark = pytest.mark.django_db

SITE = "Downtime Market"
CLUB = "Every Club"

# Subject and first text line for the kinds that no other test snapshots.
SNAPSHOTS = {
    "welcome": ("Welcome to Every Club", "Welcome to Every Club!"),
    "join_existing": (
        "Every Club: someone tried to sign up with your email",
        "Someone tried to sign up with this address at Every Club. You already have an account."
        " Sign in, or reset your password.",
    ),
    "join_approved": ("You joined Every Club", "You joined Every Club on Downtime Market."),
    "calendar_reset": (
        "Every Club: the calendar link changed",
        "A club admin of Every Club reset the club calendar link.",
    ),
    "club_transfer": ("Every Club: transfer accepted", "You now own Every Club."),
    "test": ("[Test] Every Club - Test email", "This is a test email from Every Club."),
    "reward_request": (
        "Every Club: your reward request was granted",
        "Your request was granted.",
    ),
    "newsletter_reminder": (
        "Every Club newsletter reminder: Every Session",
        "The post-session newsletter for Every Session has yet to be published.",
    ),
}


@pytest.fixture(params=CASES, ids=[c[0] for c in CASES])
def mail(request, world):  # noqa: F811
    name, build, _off = request.param
    subject, text, html = build(world)
    return name, subject, text, html


@pytest.mark.story("U1551")
def test_subject_names_the_club_or_site(mail):
    name, subject, _text, _html = mail
    assert CLUB in subject or subject.startswith(SITE), f"{name}: {subject!r}"


@pytest.mark.story("U1551")
def test_snapshot_of_subject_and_first_line(mail):
    name, subject, text, _html = mail
    if name in SNAPSHOTS:
        assert (subject, first_line(text)) == SNAPSHOTS[name]


@pytest.mark.story("U1551")
def test_text_and_html_say_the_same(mail):
    _name, _subject, text, html = mail
    assert_same_words(text, html)


@pytest.mark.story("U1551")
def test_no_empty_or_banned_wording(mail):
    name, _subject, text, html = mail
    for body in (text, html):
        assert "Not specified" not in body, name
        assert "Adventurer's Pass" not in body, name
        assert not re.search(r"\bMember (invited|sent|asked|wants)\b", body), name
    assert not re.search(r"<(h[1-6])[^>]*>\s*</\1>", html), f"{name}: empty heading"
