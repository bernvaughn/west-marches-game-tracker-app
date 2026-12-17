import pytest
from django.urls import reverse

from accounts import review_inbox
from accounts.models import Membership
from map.hooks_inbox import SOURCE
from map.models import LocationCredit, MapRequest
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


@pytest.fixture
def membership(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def credit_request(club, membership, character, tile_location):
    req = MapRequest.objects.create(
        club=club,
        kind=MapRequest.Kind.DISCOVERED,
        location=tile_location,
        tile=tile_location.tile,
        map=tile_location.tile.map,
        q=1,
        r=0,
        requested_by=membership,
        note="We found it at dusk",
    )
    req.characters.add(character)
    return req


def _messages(resp):
    return [str(m) for m in resp.context["messages"]]


def test_gm_sees_waiting_request_and_player_gets_404(
    login, club, game_master, player, credit_request, membership, character
):
    decided = MapRequest.objects.create(
        club=club, kind="visit", status="approved", requested_by=membership
    )
    decided.characters.add(character)
    resp = login(game_master).get(_inbox(club))
    assert resp.status_code == 200
    assert "Discovered: Old Watchtower" in resp.content.decode()
    assert "Visit" not in resp.content.decode()
    assert login(player).get(_inbox(club)).status_code == 404
    request = resp.wsgi_request
    assert SOURCE.visible(request)
    req = type("R", (), {"user": player, "club": club})()
    assert not SOURCE.visible(req)


def test_preview_shows_who_character_and_note(
    login, club, game_master, other_club, credit_request, other_club_member
):
    gm = login(game_master)
    resp = gm.get(_preview(club, str(credit_request.pk)))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "Player" in body and "Aria" in body and "We found it at dusk" in body
    assert gm.get(_preview(club, "999999")).status_code == 404
    assert gm.get(_preview(club, "abc")).status_code == 404
    foreign = MapRequest.objects.create(
        club=other_club,
        kind="visit",
        requested_by=Membership.objects.get(user=other_club_member, club=other_club),
    )
    assert gm.get(_preview(club, str(foreign.pk))).status_code == 404


def test_approve_matches_queue_and_second_decide_changes_nothing(
    login, club, game_master, credit_request, tile_location
):
    gm = login(game_master)
    _decide(gm, club, str(credit_request.pk), "approve")
    credit_request.refresh_from_db()
    assert credit_request.status == "approved"
    assert credit_request.decided_by.user == game_master
    assert LocationCredit.objects.filter(location=tile_location, kind="discovered").count() == 1
    assert PlayerNotice.objects.for_club(club).count() == 1
    resp = _decide(gm, club, str(credit_request.pk), "approve")
    assert review_inbox.ALREADY_DECIDED in _messages(resp)
    assert LocationCredit.objects.filter(location=tile_location).count() == 1
    assert PlayerNotice.objects.for_club(club).count() == 1


def test_reject_declines_without_credit(login, club, game_master, credit_request):
    _decide(login(game_master), club, str(credit_request.pk), "reject", "Not this time")
    credit_request.refresh_from_db()
    assert credit_request.status == "declined"
    assert not LocationCredit.objects.exists()
    assert PlayerNotice.objects.for_club(club).count() == 1


def test_feature_off_hides_source(login, club, game_master, club_features_off, credit_request):
    club_features_off(club, "map")
    gm = login(game_master)
    assert gm.get(_inbox(club), {"source": SOURCE.key}).status_code == 404
    assert SOURCE not in review_inbox.sources_for(gm.get(_inbox(club)).wsgi_request)


def test_request_without_characters_cannot_quick_approve(login, club, game_master, credit_request):
    credit_request.characters.clear()
    gm = login(game_master)
    resp = gm.get(_inbox(club))
    item = SOURCE.items(resp.wsgi_request)[0]
    assert not item.quick_approve
    _decide(gm, club, str(credit_request.pk), "approve")
    credit_request.refresh_from_db()
    assert credit_request.status == "requested"
