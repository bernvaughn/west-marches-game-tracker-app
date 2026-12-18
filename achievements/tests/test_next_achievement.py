from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from achievements import services
from play_sessions.models import PlaySession, SessionAttendance

pytestmark = pytest.mark.story("U582")


def _sheet(club, character, login, user):
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    return login(user).get(url).content.decode()


def _play(club, character, count):
    for i in range(count):
        start = timezone.now() - timedelta(days=100 - i)
        s = PlaySession.objects.create(
            club=club, title="S", starts_at=start, ends_at=start + timedelta(hours=3)
        )
        SessionAttendance.objects.create(session=s, character=character, played=True)


def test_next_row_shows_have_of_need_and_meter(club, player, character, login):
    _play(club, character, 2)
    services.sync(character, notify=False)
    html = _sheet(club, character, login, player)
    assert "2 of 5" in html
    assert "<progress" in html


def test_rule_without_count_has_no_meter(club, player, character, login):
    html = _sheet(club, character, login, player)
    assert "First magic item" in html
    assert "<progress" in html  # other groups have counts
    chunk = html.split("First magic item")[1].split("</li>")[0]
    assert "<progress" not in chunk
    assert " of " not in chunk


def test_earned_rule_moves_to_the_next_one(club, player, character, login):
    _play(club, character, 1)
    services.sync(character, notify=False)
    html = _sheet(club, character, login, player)
    assert "1 of 5" in html


def test_feature_off_hides_next_row(club, player, character, login):
    club.disabled_features = ["downtime"]
    club.save()
    html = _sheet(club, character, login, player)
    assert "Odd jobs" not in html
    assert "Pitched in" in html


def test_empty_text_stays(club, player, character, login):
    assert "No achievements yet" in _sheet(club, character, login, player)
