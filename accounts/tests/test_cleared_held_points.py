from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from downtime.models import ClearedHeldPoints

pytestmark = pytest.mark.story("U2450")


def _record(club, user=None, name="Aria", points=3, reason="Attendance at Day 1", **extra):
    return ClearedHeldPoints.objects.create(
        club=club,
        character_name=name,
        line="attendance",
        points=points,
        reason=reason,
        source="x",
        cleared_by=user,
        **extra,
    )


@pytest.fixture
def url(club):
    return reverse("accounts:club_cleared_points", args=[club.slug])


@pytest.fixture
def settings_url(club):
    return reverse("accounts:club_settings", args=[club.slug])


@pytest.mark.django_db
def test_admin_sees_records_newest_first(club_admin_client, club_admin, club, url):
    old = _record(club, club_admin, name="Older", reason="Old reason")
    new = _record(club, club_admin, name="Newer", reason="New reason", points=1)
    ClearedHeldPoints.objects.filter(pk=old.pk).update(
        cleared_at=timezone.now() - timedelta(days=2)
    )
    page = club_admin_client.get(url)
    assert page.status_code == 200
    text = page.text
    assert "Newer: 1 point" in text
    assert "Older: 3 points" in text
    assert "New reason" in text
    assert "Cleared by Admin on" in text
    assert text.index("Newer") < text.index("Older")
    assert new.pk


@pytest.mark.django_db
def test_gm_and_player_get_403(login, game_master, player, club, url):
    _record(club)
    assert login(game_master).get(url).status_code == 403
    assert login(player).get(url).status_code == 403


@pytest.mark.django_db
def test_other_club_record_absent(club_admin_client, club, other_club, url):
    _record(other_club, name="Stranger")
    _record(club, name="Local")
    text = club_admin_client.get(url).text
    assert "Local" in text
    assert "Stranger" not in text


@pytest.mark.django_db
def test_record_reads_after_character_deleted(club_admin_client, club, character, url):
    record = _record(club, name=character.name)
    record.character = character
    record.save()
    character.delete()
    assert "Aria: 3 points" in club_admin_client.get(url).text


@pytest.mark.django_db
def test_removed_account_and_negative_record(club_admin_client, club, url):
    _record(club, None, points=-1)
    text = club_admin_client.get(url).text
    assert "Aria: correction of 1 point" in text
    assert "Cleared by a removed account" in text


@pytest.mark.django_db
def test_post_is_refused(club_admin_client, club, url):
    _record(club)
    assert club_admin_client.post(url, {}).status_code == 405
    assert ClearedHeldPoints.objects.count() == 1


@pytest.mark.django_db
def test_settings_link_only_with_a_record(club_admin_client, club, url, settings_url):
    assert url not in club_admin_client.get(settings_url).text
    _record(club)
    assert url in club_admin_client.get(settings_url).text
