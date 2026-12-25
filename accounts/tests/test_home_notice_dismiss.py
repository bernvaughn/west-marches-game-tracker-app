import pytest
from django.urls import reverse

from accounts.models import Membership

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1051")]


def url(notice):
    return reverse("accounts:dismiss_home_notice", args=["club-a", notice])


@pytest.mark.parametrize(
    "notice,field",
    [("timezone", "timezone_notice_done_at"), ("first_steps", "first_steps_dismissed_at")],
)
def test_admin_dismiss(club, club_admin, login, notice, field):
    client = login(club_admin)
    resp = client.post(url(notice))
    assert resp.status_code == 302
    assert resp["Location"] == "/c/club-a/"
    first = getattr(Membership.objects.get(user=club_admin), field)
    assert first is not None
    client.post(url(notice))
    assert getattr(Membership.objects.get(user=club_admin), field) == first


def test_bad_notice(club, club_admin, login):
    assert login(club_admin).post(url("bogus")).status_code == 404


def test_get_not_allowed(club, club_admin, login):
    assert login(club_admin).get(url("timezone")).status_code == 405


def test_player_and_gm_refused(club, player, game_master, login):
    assert login(player).post(url("timezone")).status_code == 403
    assert login(game_master).post(url("timezone")).status_code == 403


def test_safe_next(club, club_admin, login):
    resp = login(club_admin).post(url("timezone"), {"next": "/c/club-a/accounts/"})
    assert resp["Location"] == "/c/club-a/accounts/"


def test_unsafe_next(club, club_admin, login):
    resp = login(club_admin).post(url("timezone"), {"next": "https://evil.example/"})
    assert resp["Location"] == "/c/club-a/"


@pytest.mark.story("U1411")
def test_all_done_card_gone_after_dismiss(club, club_admin, login, monkeypatch):
    import accounts.templatetags.first_steps_tags as tags

    monkeypatch.setattr(tags, "all_done", lambda rows: True)
    client = login(club_admin)
    assert b'id="first-steps"' in client.get("/c/club-a/").content
    client.post(url("first_steps"))
    assert b'id="first-steps"' not in client.get("/c/club-a/").content
