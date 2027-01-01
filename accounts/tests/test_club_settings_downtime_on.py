from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.features import feature_enabled, set_feature
from accounts.tests.test_club_settings_one_save import _post_data
from downtime.models import ClearedHeldPoints, DowntimePointEntry
from play_sessions.models import PlaySession, SessionAward, SessionRsvpAward
from quests.models import Quest, QuestCompletion

pytestmark = pytest.mark.story("U2444")


@pytest.fixture(autouse=True)
def downtime_off(club):
    set_feature(club, "downtime", False)


@pytest.fixture
def url(club):
    return reverse("accounts:club_settings", args=[club.slug])


def features_post(club, **extra):
    from accounts.features import FEATURES, feature_switch_on

    data = {"form": "features"}
    for feature in FEATURES:
        if feature_switch_on(club, feature.key):
            data[f"feature_{feature.key}"] = "on"
    data["feature_downtime"] = "on"
    data.update(extra)
    return data


def hold_all(club, character):
    now = timezone.now()
    today = timezone.localdate()
    future = PlaySession.objects.create(club=club, title="Forest", starts_at=now + timedelta(1))
    SessionRsvpAward.objects.create(session=future, character=character, held_points=1)
    past = PlaySession.objects.create(club=club, title="Lake", starts_at=now - timedelta(days=2))
    SessionRsvpAward.objects.create(session=past, character=character, held_points=2)
    SessionAward.objects.create(session=past, character=character, points=0, held_points=3)
    quest = Quest.objects.create(club=club, name="The tower", start_date=today)
    QuestCompletion.objects.create(
        quest=quest, character=character, date=today, held_downtime_points=4
    )


def on(club):
    club.refresh_from_db()
    return feature_enabled(club, "downtime")


def total():
    return sum(DowntimePointEntry.objects.values_list("delta", flat=True))


@pytest.mark.django_db
def test_step_shows_each_row_and_saves_nothing(club, character, club_admin_client, url):
    hold_all(club, character)
    page = club_admin_client.post(url, features_post(club))
    assert page.status_code == 200
    for text in (
        "RSVPs for upcoming sessions: 1 point for 1 character",
        "Turn on and pay",
        "clear its held points for good",
    ):
        assert text in page.text
    for key in ("past_rsvp", "attendance", "quests"):
        assert f'name="pay" value="{key}" checked' in page.text
    assert not on(club)
    assert not DowntimePointEntry.objects.exists()


@pytest.mark.django_db
def test_confirm_pays_ticked_lines(club, character, club_admin_client, url):
    hold_all(club, character)
    data = features_post(club, confirm_held="1", pay=["past_rsvp", "attendance", "quests"])
    result = club_admin_client.post(url, data, follow=True)
    assert on(club)
    assert total() == 1 + 2 + 3 + 4
    assert "Paid Quest rewards" in result.text


@pytest.mark.django_db
def test_unticked_line_is_cleared(club, character, club_admin_client, club_admin, url):
    hold_all(club, character)
    data = features_post(club, confirm_held="1", pay=["quests", "bogus"])
    result = club_admin_client.post(url, data, follow=True)
    assert "Cleared" in result.text
    assert total() == 1 + 4
    cleared = ClearedHeldPoints.objects.filter(cleared_by=club_admin)
    assert cleared.count() == 2


@pytest.mark.django_db
def test_cancel_changes_nothing(club, character, club_admin_client, url):
    hold_all(club, character)
    club_admin_client.post(url, features_post(club))
    assert not on(club)
    assert not DowntimePointEntry.objects.exists()
    assert not ClearedHeldPoints.objects.exists()


@pytest.mark.django_db
def test_nothing_held_has_no_step(club, club_admin_client, url):
    result = club_admin_client.post(url, features_post(club), follow=True)
    assert on(club)
    assert "Turn on and pay" not in result.text


@pytest.mark.django_db
def test_only_upcoming_rsvp_pays_without_step(club, character, club_admin_client, url):
    future = PlaySession.objects.create(
        club=club, title="Forest", starts_at=timezone.now() + timedelta(days=1)
    )
    SessionRsvpAward.objects.create(session=future, character=character, held_points=1)
    result = club_admin_client.post(url, features_post(club), follow=True)
    assert "Turn on and pay" not in result.text
    assert "Paid RSVPs for upcoming sessions" in result.text
    assert total() == 1


@pytest.mark.django_db
def test_double_submit_pays_once(club, character, club_admin_client, url):
    hold_all(club, character)
    data = features_post(club, confirm_held="1", pay=["past_rsvp", "attendance", "quests"])
    club_admin_client.post(url, data)
    club_admin_client.post(url, data)
    assert total() == 10


@pytest.mark.django_db
def test_whole_page_save_follows_same_rule(club, character, club_admin_client, url):
    hold_all(club, character)
    data = _post_data(club, feature_downtime="on")
    page = club_admin_client.post(url, data)
    assert "Turn on and pay" in page.text
    assert 'name="pay" value="quests" checked form="club-settings-form"' in page.text
    assert not on(club)
    assert not DowntimePointEntry.objects.exists()


@pytest.mark.django_db
def test_gm_who_is_not_admin_gets_403(club, character, login, game_master, url):
    hold_all(club, character)
    client = login(game_master)
    data = features_post(club, confirm_held="1", pay=["quests"])
    assert client.post(url, data).status_code == 403
    assert not on(club)
    assert not DowntimePointEntry.objects.exists()


@pytest.mark.django_db
def test_step_reads_negative_line_as_taking_back(club, character, club_admin_client, url):
    past = PlaySession.objects.create(
        club=club, title="Lake", starts_at=timezone.now() - timedelta(days=2)
    )
    SessionAward.objects.create(session=past, character=character, points=4, held_points=3)
    today = timezone.localdate()
    quest = Quest.objects.create(club=club, name="The tower", start_date=today)
    QuestCompletion.objects.create(
        quest=quest, character=character, date=today, held_downtime_points=4
    )
    page = club_admin_client.post(url, features_post(club))
    assert "Attendance at past sessions: takes back 1 point from 1 character" in page.text
    assert "Show details for attendance at past sessions" in page.text
    assert "This includes a correction" not in page.text
