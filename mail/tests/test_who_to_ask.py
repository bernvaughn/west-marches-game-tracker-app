from pathlib import Path

import pytest

TEMPLATES = Path(__file__).resolve().parent.parent / "templates" / "mail"
NAMES = [
    "join_confirm.html",
    "join_confirm.txt",
    "email_rsvp_confirm.html",
    "password_changed.html",
    "password_changed.txt",
    "email_changed.html",
    "email_changed.txt",
    "security_upgraded.html",
    "security_upgraded.txt",
    "unsubscribe.html",
]


@pytest.mark.story("U988")
@pytest.mark.parametrize("name", NAMES)
def test_mail_names_a_club_admin(name):
    body = (TEMPLATES / name).read_text()
    assert "a club admin" in body
    for old in ("club administrator", "your club admin", "the club admin"):
        assert old not in body
