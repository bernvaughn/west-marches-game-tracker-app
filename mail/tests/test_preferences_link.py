"""Emails that can be turned off link to My email settings."""

from datetime import timedelta

import pytest
from django.conf import settings

from mail.builders_sessions import OldSession, build_changed
from mail.tests.test_every_email import CASES, START, world  # noqa: F401
from mail.views.preferences import KIND_CONFIG

pytestmark = pytest.mark.django_db

TURNED_OFF = [c for c in CASES if c[2]]


@pytest.mark.story("U1544")
@pytest.mark.parametrize("case", TURNED_OFF, ids=[c[0] for c in TURNED_OFF])
def test_email_links_to_settings(world, case):  # noqa: F811
    _name, build, _off = case
    _subject, text, html = build(world)
    url = f"{settings.SITE_URL}/c/{world.club.slug}/mail/preferences/"
    assert url in text
    assert url in html
    assert "/mail/unsubscribe/" in text
    assert "/mail/unsubscribe/" in html


@pytest.mark.story("U1544")
def test_change_email_without_member_links_to_settings(world):  # noqa: F811
    old = OldSession(START - timedelta(days=1), None, "")
    _subject, text, html = build_changed(world.club, world.session, old)
    url = f"{settings.SITE_URL}/c/{world.club.slug}/mail/preferences/"
    assert url in text
    assert url in html
    assert "/mail/unsubscribe/" not in text
    assert "/mail/unsubscribe/" not in html


@pytest.mark.story("U1544")
def test_notice_row_names_every_notice():
    text = KIND_CONFIG["notice"]["description"]
    for word in ("canceled", "changed", "reward request", "join"):
        assert word in text
