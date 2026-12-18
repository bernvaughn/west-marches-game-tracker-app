import pytest
from django.urls import reverse

from accounts import review_inbox
from accounts.models import Membership
from player_characters.models import Character
from player_items.hooks_inbox import SOURCE, _encode_key
from player_items.models import PlayerItem

pytestmark = [pytest.mark.story("U574"), pytest.mark.django_db]


def _inbox(club):
    return reverse("accounts:review_inbox", args=[club.slug])


def _preview(club, key):
    return reverse("accounts:review_inbox_preview", args=[club.slug, SOURCE.key, key])


def _decide(client, club, key, action):
    return client.post(
        reverse("accounts:review_inbox_decide", args=[club.slug]),
        {"source": SOURCE.key, "item_key": key, "action": action, "reason": ""},
        follow=True,
    )


def _make(club, character, name="Sword", quantity=1, review="open"):
    return PlayerItem.objects.create(
        club=club, character=character, name=name, quantity=quantity, review=review
    )


def _key(name):
    return _encode_key(PlayerItem.objects.filter(name=name).first().name_key)


def _messages(resp):
    return [str(m) for m in resp.context["messages"]]


def test_admin_sees_open_group_only(login, club, club_admin, game_master, player, character):
    _make(club, character, "Sword")
    _make(club, character, "Shield", review="left_as_is")
    body = login(club_admin).get(_inbox(club)).content.decode()
    assert "Sword" in body and "Shield" not in body
    gm = login(game_master)
    assert SOURCE not in review_inbox.sources_for(gm.get(_inbox(club)).wsgi_request)
    for user in (game_master, player):
        req = type("R", (), {"user": user, "club": club})()
        assert not SOURCE.visible(req)


def test_preview_lists_characters_and_totals(login, club, club_admin, character, other_club):
    _make(club, character, "Sword", 2)
    admin = login(club_admin)
    resp = admin.get(_preview(club, _key("Sword")))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "Aria" in body and "Total quantity" in body
    foreign_owner = Membership.objects.create(club=other_club, user=club_admin, is_club_admin=True)
    foreign = Character.objects.create(club=other_club, owner=foreign_owner, name="Zed")
    _make(other_club, foreign, "Dagger")
    assert admin.get(_preview(club, _key("Dagger"))).status_code == 404
    assert admin.get(_preview(club, "!!!")).status_code == 404


def test_reject_leaves_group_once(login, club, club_admin, character):
    a = _make(club, character, "Sword")
    b = _make(club, character, "sword ")
    admin = login(club_admin)
    _decide(admin, club, _key("Sword"), "reject")
    for row in (a, b):
        row.refresh_from_db()
        assert row.review == "left_as_is"
    resp = _decide(admin, club, _key("Sword"), "reject")
    assert review_inbox.ALREADY_DECIDED in _messages(resp)


def test_approve_opens_page_and_open_url(login, club, club_admin, character):
    row = _make(club, character, "Sword")
    admin = login(club_admin)
    resp = _decide(admin, club, _key("Sword"), "approve")
    assert review_inbox.OPEN_PAGE in _messages(resp)
    row.refresh_from_db()
    assert row.review == "open"
    item = SOURCE.items(resp.wsgi_request)[0]
    assert "?q=Sword" in item.open_url
    assert item.quick_reject and not item.quick_approve


def test_name_with_slash(login, club, club_admin, character):
    row = _make(club, character, "Ale/mead")
    admin = login(club_admin)
    assert admin.get(_inbox(club)).status_code == 200
    assert admin.get(_preview(club, _key("Ale/mead"))).status_code == 200
    _decide(admin, club, _key("Ale/mead"), "reject")
    row.refresh_from_db()
    assert row.review == "left_as_is"
