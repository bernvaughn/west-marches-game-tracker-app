import pytest
from django.urls import reverse

from accounts import review_inbox
from accounts.models import Membership
from downtime import services
from downtime.hooks_inbox import SOURCE
from downtime.models import DowntimePointEntry, DowntimePointRequest
from player_items.models import PlayerNotice

pytestmark = pytest.mark.story("U574")


def _inbox(club):
    return reverse("accounts:review_inbox", args=[club.slug])


def _preview(club, key):
    return reverse("accounts:review_inbox_preview", args=[club.slug, SOURCE.key, key])


def _decide(client, club, key, action, reason=""):
    return client.post(
        reverse("accounts:review_inbox_decide", args=[club.slug]),
        {"source": SOURCE.key, "item_key": key, "action": action, "reason": reason},
        follow=True,
    )


def _messages(resp):
    return [str(m) for m in resp.context["messages"]]


@pytest.fixture
def membership(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def point_request(club, membership, character):
    req = DowntimePointRequest.objects.create(
        club=club, requested_by=membership, points=3, note="Good session"
    )
    req.characters.add(character)
    return req


def test_gm_sees_waiting_request_and_player_gets_404(
    login, club, game_master, player, point_request, membership
):
    DowntimePointRequest.objects.create(
        club=club, requested_by=membership, points=9, status="approved"
    )
    resp = login(game_master).get(_inbox(club))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "3 downtime points for Aria" in body
    assert "9 downtime points" not in body
    assert login(player).get(_inbox(club)).status_code == 404
    req = type("R", (), {"user": player, "club": club})()
    assert not SOURCE.visible(req)


def test_preview_and_unknown_or_foreign_keys(
    login, club, game_master, other_club, point_request, django_user_model
):
    gm = login(game_master)
    body = gm.get(_preview(club, str(point_request.pk))).content.decode()
    assert "Player" in body and "Aria" in body and "Good session" in body
    assert gm.get(_preview(club, "999999")).status_code == 404
    outsider = django_user_model.objects.create_user("o@example.com", password="pw")
    foreign = DowntimePointRequest.objects.create(
        club=other_club,
        requested_by=Membership.objects.create(user=outsider, club=other_club),
        points=1,
    )
    assert gm.get(_preview(club, str(foreign.pk))).status_code == 404


def test_approve_matches_queue_and_second_decide_changes_nothing(
    login, club, game_master, character, point_request
):
    gm = login(game_master)
    _decide(gm, club, str(point_request.pk), "approve")
    point_request.refresh_from_db()
    assert point_request.status == "approved"
    entry = DowntimePointEntry.objects.get(character=character)
    assert entry.delta == 3
    assert PlayerNotice.objects.for_club(club).count() == 1
    resp = _decide(gm, club, str(point_request.pk), "approve")
    assert review_inbox.ALREADY_DECIDED in _messages(resp)
    assert DowntimePointEntry.objects.count() == 1
    assert PlayerNotice.objects.for_club(club).count() == 1


def test_reject_puts_reason_in_notice(login, club, game_master, point_request):
    _decide(login(game_master), club, str(point_request.pk), "reject", "Too many already")
    point_request.refresh_from_db()
    assert point_request.status == "declined"
    assert not DowntimePointEntry.objects.exists()
    assert "Too many already" in PlayerNotice.objects.for_club(club).get().text


def test_feature_off_hides_source(login, club, game_master, club_features_off, point_request):
    club_features_off(club, "downtime")
    assert login(game_master).get(_inbox(club), {"source": SOURCE.key}).status_code == 404


def test_downtime_error_leaves_request_pending(
    login, club, game_master, point_request, monkeypatch
):
    def boom(*args, **kwargs):
        raise services.DowntimeError("No points today.")

    monkeypatch.setattr(services, "award", boom)
    resp = _decide(login(game_master), club, str(point_request.pk), "approve")
    assert "No points today." in _messages(resp)
    point_request.refresh_from_db()
    assert point_request.status == "pending"
    assert not PlayerNotice.objects.exists()
