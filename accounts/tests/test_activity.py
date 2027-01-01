import datetime
from unittest import mock

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts import activity
from accounts.models import Club, Membership, User
from accounts.passwords import get_or_create_member
from accounts.plan_limits import usage
from play_sessions.models import PlayerRSVP, PlaySession, SessionAttendance
from player_characters.models import Character

pytestmark = pytest.mark.django_db


def ago(days):
    return timezone.now() - datetime.timedelta(days=days)


def member(club, name, joined=100, **kwargs):
    user = User.objects.create_user(f"{name}@example.com", password="x", display_name=name)
    m = Membership.objects.create(user=user, club=club, **kwargs)
    Membership.objects.filter(pk=m.pk).update(created=ago(joined))
    m.refresh_from_db()
    return m


def session(club, days):
    return PlaySession.objects.create(club=club, title=f"s{days}", starts_at=ago(days))


def played(club, m, s):
    c, _ = Character.objects.get_or_create(club=club, owner=m, name=f"c{m.pk}")
    SessionAttendance.objects.create(session=s, character=c, played=True)
    return c


@pytest.fixture
def club():
    return Club.objects.create(name="Club", slug="club")


def status(club, m):
    m.refresh_from_db()
    return activity.statuses(club, [m])[m.pk]


@pytest.mark.story("U396")
def test_status_rules(club):
    old = session(club, 30)
    regular, lapsed = member(club, "regular"), member(club, "lapsed")
    fresh = member(club, "fresh", joined=1)
    absent = member(club, "absent")
    played(club, regular, old)
    played(club, lapsed, old)
    assert status(club, lapsed) == activity.ACTIVE  # one completed session only
    assert status(club, fresh) == activity.NEW
    session(club, 20)
    played(club, regular, session(club, 10))
    assert status(club, regular) == activity.ACTIVE
    assert status(club, lapsed) == activity.INACTIVE
    assert status(club, absent) == activity.INACTIVE
    assert status(club, fresh) == activity.NEW
    Membership.objects.filter(pk=lapsed.pk).update(last_seen=ago(1))
    assert status(club, lapsed) == activity.ACTIVE


@pytest.mark.story("U396")
def test_last_seen_written_at_most_once_an_hour(club, client):
    m = member(club, "p")
    client.force_login(m.user)
    url = reverse("accounts:index", args=[club.slug])
    client.get(url)
    m.refresh_from_db()
    first = m.last_seen
    assert first is not None
    client.get(url)
    m.refresh_from_db()
    assert m.last_seen == first


@pytest.mark.story("U396")
def test_only_staff_see_the_inactive_label(club, client):
    session(club, 20)
    session(club, 10)
    admin = member(club, "boss", is_club_admin=True)
    player = member(club, "player")
    url = reverse("accounts:index", args=[club.slug])
    client.force_login(player.user)
    assert "Inactive" not in client.get(url).content.decode()
    client.force_login(admin.user)
    assert "Inactive" in client.get(url).content.decode()


@pytest.mark.story("U397")
def test_deactivate_removes_access_and_reactivate_restores_it(club, client):
    admin = member(club, "boss", is_club_admin=True)
    player = member(club, "gone", is_game_master=True)
    hero = played(club, player, session(club, 5))
    url = reverse("accounts:member_deactivate", args=[club.slug, player.pk])
    client.force_login(player.user)
    assert client.post(url, {"reason": "left"}).status_code == 403

    client.force_login(admin.user)
    assert client.post(url, {"reason": ""}).status_code == 200
    assert client.post(url, {"reason": "left", "note": "private note"}).status_code == 302
    player.refresh_from_db()
    assert player.deactivated_at and not player.is_game_master
    assert usage(club)["players"] == 1
    assert hero not in Character.objects.for_club(club).present()
    assert Character.objects.filter(pk=hero.pk).exists()

    index = reverse("accounts:index", args=[club.slug])
    assert "private note" in client.get(index).content.decode()
    client.force_login(player.user)
    page = client.get(index)
    assert page.status_code == 403
    assert "no longer have access" in page.content.decode()

    get_or_create_member(club, player.user.email)
    assert client.get(index).status_code == 200
    assert "private note" not in client.get(index).content.decode()


@pytest.mark.story("U397")
def test_admin_cannot_deactivate_self_and_other_clubs_are_out_of_reach(club, client):
    admin = member(club, "boss", is_club_admin=True)
    other = member(Club.objects.create(name="O", slug="o"), "other")
    client.force_login(admin.user)
    client.post(
        reverse("accounts:member_deactivate", args=[club.slug, admin.pk]), {"reason": "left"}
    )
    admin.refresh_from_db()
    assert admin.deactivated_at is None
    url = reverse("accounts:member_deactivate", args=[club.slug, other.pk])
    assert client.post(url, {"reason": "left"}).status_code == 404


@pytest.mark.story("U397")
def test_accepting_a_transfer_and_readding_bring_a_player_back(club):
    player = member(club, "back")
    Membership.objects.filter(pk=player.pk).update(deactivated_at=ago(1))
    get_or_create_member(club, player.user.email, is_game_master=True)
    player.refresh_from_db()
    assert player.deactivated_at is None and player.is_game_master


@pytest.mark.story("U397")
def test_deactivated_member_cannot_be_given_roles(club, client):
    admin = member(club, "boss", is_club_admin=True)
    gone = member(club, "gone")
    Membership.objects.filter(pk=gone.pk).update(deactivated_at=ago(1))
    client.force_login(admin.user)
    url = reverse("accounts:member_roles", args=[club.slug, gone.pk])
    assert client.post(url, {"is_club_admin": "on"}).status_code == 404


@pytest.mark.story("U396")
def test_answers_given_by_someone_else_are_not_activity(club):
    boss, absent = member(club, "boss", is_club_admin=True), member(club, "absent")
    played(club, absent, session(club, 30))
    session(club, 20)
    recent = session(club, 10)
    PlayerRSVP.objects.create(session=recent, member=absent, answer="no", answered_by=boss.user)
    assert status(club, absent) == activity.INACTIVE
    PlayerRSVP.objects.filter(member=absent).update(answered_by=absent.user)
    assert status(club, absent) == activity.ACTIVE


@pytest.mark.story("U657")
def test_new_lasts_thirty_days_for_a_member_who_has_not_played(club):
    _crowd(club, new=0, old=2)
    assert status(club, member(club, "fresh", joined=29)) == activity.NEW
    assert status(club, member(club, "settled", joined=31)) == activity.ACTIVE


@pytest.mark.story("U657")
def test_old_member_who_never_played_follows_the_seen_rule(club):
    session(club, 20)
    session(club, 10)
    m = member(club, "old", joined=100)
    Membership.objects.filter(pk=m.pk).update(created=ago(31), last_seen=ago(15))
    # Joined 31 days ago and missed two sessions: inactive.
    assert status(club, m) == activity.INACTIVE


@pytest.mark.story("U657")
def test_recent_member_who_played_is_not_new(club):
    m = member(club, "keen", joined=10)
    played(club, m, session(club, 5))
    assert status(club, m) != activity.NEW


def _at(year, month, day, hour, minute=0):
    return datetime.datetime(year, month, day, hour, minute, tzinfo=datetime.UTC)


def _touch_at(m, club, when):
    with mock.patch("django.utils.timezone.now", return_value=when):
        activity.touch(m, club)
    m.refresh_from_db()


@pytest.mark.story("U1005")
def test_first_visit_of_a_new_day_keeps_the_old_visit(club):
    m = member(club, "p")
    old = _at(2026, 3, 1, 12)
    Membership.objects.filter(pk=m.pk).update(last_seen=old)
    m.refresh_from_db()
    now = _at(2026, 3, 3, 12)
    _touch_at(m, club, now)
    assert (m.last_seen, m.seen_before_today) == (now, old)


@pytest.mark.story("U1005")
def test_later_visit_the_same_day_leaves_it_alone(club):
    m = member(club, "p")
    old = _at(2026, 3, 1, 12)
    Membership.objects.filter(pk=m.pk).update(last_seen=old)
    m.refresh_from_db()
    _touch_at(m, club, _at(2026, 3, 3, 9))
    later = _at(2026, 3, 3, 15)
    _touch_at(m, club, later)
    assert (m.last_seen, m.seen_before_today) == (later, old)


@pytest.mark.story("U1005")
def test_touch_with_no_last_seen_leaves_it_empty(club):
    m = member(club, "p")
    _touch_at(m, club, _at(2026, 3, 3, 9))
    assert m.last_seen is not None
    assert m.seen_before_today is None


@pytest.mark.story("U1005")
def test_day_edge_uses_the_club_time_zone(club):
    club.timezone = "Pacific/Auckland"  # UTC+13 in March
    club.save()
    # Same UTC date, different club-local dates: copies.
    a = member(club, "a")
    old = _at(2026, 3, 3, 10)  # 23:00 on the 3rd, local
    Membership.objects.filter(pk=a.pk).update(last_seen=old)
    a.refresh_from_db()
    _touch_at(a, club, _at(2026, 3, 3, 12))  # 01:00 on the 4th, local
    assert a.seen_before_today == old
    # Different UTC dates, same club-local date: does not copy.
    b = member(club, "b")
    Membership.objects.filter(pk=b.pk).update(last_seen=_at(2026, 3, 3, 12))
    b.refresh_from_db()
    _touch_at(b, club, _at(2026, 3, 4, 8))  # 21:00 on the 4th, local
    assert b.seen_before_today is None


@pytest.mark.story("U1005")
def test_last_visit_before_today_runs_no_query(club, django_assert_num_queries):
    club.timezone = "Pacific/Auckland"
    club.save()
    m = member(club, "p")
    before, earlier = _at(2026, 3, 1, 12), _at(2026, 3, 3, 12)
    now = _at(2026, 3, 3, 14)  # 03:00 on the 4th, local
    with mock.patch("django.utils.timezone.now", return_value=now):
        with django_assert_num_queries(0):
            assert activity.last_visit_before_today(m, club) is None
            m.last_seen, m.seen_before_today = earlier, before
            # last_seen is on the 4th local, the same day as now: use seen_before_today.
            assert activity.last_visit_before_today(m, club) == before
            m.last_seen = _at(2026, 3, 3, 10)  # 23:00 on the 3rd, local: before today
            assert activity.last_visit_before_today(m, club) == m.last_seen


@pytest.mark.story("U1005")
def test_rolling_over_a_day_adds_no_query(club, client):
    m = member(club, "p")
    client.force_login(m.user)
    url = reverse("accounts:index", args=[club.slug])

    def run():
        with CaptureQueriesContext(connection) as ctx:
            client.get(url)
        updates = [
            q for q in ctx.captured_queries if q["sql"].startswith('UPDATE "accounts_membership"')
        ]
        return len(ctx), updates

    run()  # warm up the session and caches
    Membership.objects.filter(pk=m.pk).update(last_seen=None)
    first, updates = run()
    assert len(updates) == 1
    Membership.objects.filter(pk=m.pk).update(last_seen=ago(2))
    rolled, updates = run()
    assert rolled == first
    assert len(updates) == 1
    assert "seen_before_today" in updates[0]["sql"]
    again, updates = run()
    assert again == first - 1
    assert updates == []


def _crowd(club, new, old):
    for i in range(new):
        member(club, f"newbie{i}", joined=5)
    olds = [member(club, f"vet{i}", joined=100) for i in range(old)]
    return olds


@pytest.mark.story("U1323")
def test_new_hides_for_everyone_while_most_members_are_new(club):
    fresh = member(club, "fresh", joined=5)
    _crowd(club, new=1, old=1)
    assert status(club, fresh) != activity.NEW


@pytest.mark.story("U1323")
def test_new_shows_while_a_minority_is_new(club):
    fresh = member(club, "fresh", joined=5)
    _crowd(club, new=0, old=2)
    assert status(club, fresh) == activity.NEW


@pytest.mark.story("U1323")
def test_deactivated_members_do_not_count_toward_the_new_share(club):
    fresh = member(club, "fresh", joined=5)
    _crowd(club, new=0, old=1)
    member(club, "gone1", joined=5, deactivated_at=timezone.now())
    member(club, "gone2", joined=5, deactivated_at=timezone.now())
    assert status(club, fresh) == activity.NEW


@pytest.mark.story("U1323")
def test_a_subset_call_uses_the_club_wide_share(club):
    fresh = member(club, "fresh", joined=5)
    _crowd(club, new=2, old=1)
    assert activity.statuses(club, [fresh])[fresh.pk] != activity.NEW


def _table(club, m, s, **kwargs):
    from play_sessions.models import SessionTable

    return SessionTable.objects.create(session=s, gm=m.user, **kwargs)


def _three_sessions(club):
    return [session(club, 30), session(club, 20), session(club, 10)]


@pytest.mark.story("U396")
def test_gm_who_ran_a_table_is_active(club):
    _, _, newest = _three_sessions(club)
    gm = member(club, "gm", is_game_master=True)
    _table(club, gm, newest, name="Cellar")
    assert status(club, gm) == activity.ACTIVE


@pytest.mark.story("U396")
def test_gm_and_admin_seen_recently_are_not_inactive(club):
    _three_sessions(club)
    gm = member(club, "gm", is_game_master=True, last_seen=ago(1))
    admin = member(club, "admin", is_club_admin=True, last_seen=ago(1))
    player = member(club, "player", last_seen=ago(1))
    assert status(club, gm) == activity.ACTIVE
    assert status(club, admin) == activity.ACTIVE
    assert status(club, player) == activity.INACTIVE


@pytest.mark.story("U396")
def test_gm_not_seen_and_running_nothing_is_inactive(club):
    _three_sessions(club)
    gm = member(club, "gm", is_game_master=True, last_seen=ago(60))
    assert status(club, gm) == activity.INACTIVE


@pytest.mark.story("U396")
def test_tables_in_canceled_or_future_sessions_do_not_count(club):
    _three_sessions(club)
    canceled = PlaySession.objects.create(club=club, title="c", starts_at=ago(5), cancelled=True)
    future = PlaySession.objects.create(
        club=club, title="f", starts_at=timezone.now() + datetime.timedelta(days=5)
    )
    gm = member(club, "gm", is_game_master=True)
    _table(club, gm, canceled, name="A")
    _table(club, gm, future, name="B")
    assert status(club, gm) == activity.INACTIVE
