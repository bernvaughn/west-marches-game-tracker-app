"""One look D2: mail pages use the shared back link, date, pill and empty panel."""

import pytest
from django.urls import reverse
from django.utils.formats import date_format

from mail.models import ClubMailSettings, EmailMessage

pytestmark = pytest.mark.django_db


@pytest.mark.story("U639")
def test_reminder_settings_back_link(club, club_admin, login):
    html = login(club_admin).get(reverse("mail:reminder_settings", args=[club.slug])).content
    assert b"Back to club home" in html


@pytest.mark.story("U640")
def test_log_uses_datetime_format(club, club_admin, login):
    msg = EmailMessage.objects.create(
        club=club, kind="welcome", to_address="a@club.com", subject="Hi"
    )
    html = login(club_admin).get(reverse("mail:log", args=[club.slug])).content.decode()
    from django.utils import timezone

    assert date_format(timezone.localtime(msg.created), "DATETIME_FORMAT") in html


@pytest.mark.story("U642")
@pytest.mark.story("U660")
def test_test_card_empty_then_pill(club, club_admin, login):
    c = login(club_admin)
    url = reverse("accounts:club_settings", args=[club.slug])
    html = c.get(url).content.decode()
    assert "wm-empty--compact" in html
    EmailMessage.objects.create(
        club=club, kind="test", to_address="a@club.com", subject="[Test]", status="sent"
    )
    html = c.get(url).content.decode()
    assert "wm-badge--success" in html
    assert "wm-empty--compact" not in html


@pytest.mark.story("U641")
def test_preferences_use_pills(club, player, login):
    ClubMailSettings.objects.get_or_create(club=club)
    html = login(player).get(reverse("mail:preferences", args=[club.slug])).content.decode()
    assert "wm-badge" in html
    assert 'class="badge' not in html
