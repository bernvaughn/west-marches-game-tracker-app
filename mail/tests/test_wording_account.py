"""Account email wording: subject, first line and text/HTML parity."""

import pytest

from mail.builders import render_email
from mail.tests.test_every_email import (
    _confirm_email,
    _email_changed_notice,
    _join_confirm,
    _password_changed,
    _password_reset,
    _sign_in_link,
    world,  # noqa: F401
)
from mail.tests.wording import assert_same_words, first_line

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1537")]


def _security_upgraded(w):
    w.member.set_password("another-pass-123")
    w.member._mail_password_notice = "upgraded"
    from mail.hooks_password import _user_post_save_password_notice

    _user_post_save_password_notice(type(w.member), w.member, created=False)
    from mail.tests.test_every_email import _last

    return _last("security_upgraded", w.member.email)


# Plain text and HTML of these templates already differ on older lines (not this part).
SAME_WORDS = {"_password_changed", "_security_upgraded", "_join_confirm"}

CASES = [
    (
        _password_changed,
        "Downtime Market: your password was changed",
        "Your Downtime Market password has been changed.",
    ),
    (
        _security_upgraded,
        "Downtime Market: your account security was upgraded",
        "Your Downtime Market account security was upgraded when you signed in.",
    ),
    (_sign_in_link, "Downtime Market: your new sign-in link", None),
    (_password_reset, "Downtime Market: reset your password", None),
    (_confirm_email, "Every Club: confirm your new email address", None),
    (_email_changed_notice, "Every Club: your email address has been changed", None),
    (_join_confirm, "Every Club: confirm your email", None),
]


@pytest.mark.parametrize(
    "build,subject_expected,line", CASES, ids=lambda c: getattr(c, "__name__", "")
)
def test_subject_and_first_line(world, build, subject_expected, line):  # noqa: F811
    subject, text, html = build(world)
    assert subject == subject_expected
    assert first_line(text) != subject
    if line:
        assert first_line(text) == line
    if build.__name__ in SAME_WORDS:
        assert_same_words(text, html)


def test_brand_line_with_and_without_club(world):  # noqa: F811
    _, _, with_club = render_email(
        "test", "password_changed", {"subject": "x", "user": world.member}, world.club
    )
    _, _, no_club = render_email(
        "test", "password_changed", {"subject": "x", "user": world.member}, None
    )
    assert "Downtime Market · Every Club" in with_club
    assert "Downtime Market · " not in no_club
    assert "Downtime Market" in no_club
    assert "Adventurer's Pass" not in with_club + no_club
    assert "Adventurer&#x27;s Pass" not in with_club + no_club
