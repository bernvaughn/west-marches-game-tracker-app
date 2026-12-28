"""Tests for the "Look over your starter content" page (U1060) and real seeding (U1053)."""

import pytest
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from accounts.first_steps import step_rows
from accounts.models import Club, StarterPiece, User
from accounts.starter_content import seed_starter_content
from accounts.starter_review import starter_rows
from config import plans
from downtime.models import DowntimeAction
from goals.models import ClubGoal
from map.models import HexMap, Location
from play_sessions.models import Rumour
from quests.models import Quest
from shops.models import Shop

pytestmark = pytest.mark.django_db


def _new_club(plan, slug):
    owner = User.objects.create_user(f"{slug}@example.com", password="pw", display_name="O")
    owner.plan = plan
    owner.save()
    club = Club.objects.create(name=slug, slug=slug, owner=owner)
    seed_new_club(club)
    seed_starter_content(club)
    return club


def _url(club, name, *args):
    return reverse(f"accounts:{name}", args=[club.slug, *args])


def _admin(club, login):
    user = User.objects.create_user("a@example.com", password="pw", display_name="A")
    from accounts.models import Membership

    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return login(user)


@pytest.mark.story("U1053")
def test_free_club_gets_three_pieces_and_plus_club_gets_six():
    free = _new_club(plans.FREE, "free-club")
    plus = _new_club(plans.PLUS, "plus-club")
    assert DowntimeAction.objects.filter(club=free).count() == 3
    assert Rumour.objects.filter(club=free).count() == 1
    assert ClubGoal.objects.filter(club=free).count() == 1
    assert not Quest.objects.filter(club=free).exists()
    assert not HexMap.objects.filter(club=free).exists()
    assert DowntimeAction.objects.filter(club=plus).count() == 4
    assert Quest.objects.filter(club=plus).count() == 1
    assert HexMap.objects.filter(club=plus).count() == 1
    assert Rumour.objects.filter(club=plus).count() == 1
    assert ClubGoal.objects.filter(club=plus).count() == 1
    assert StarterPiece.objects.filter(club=plus, status="seeded").count() == 6


@pytest.mark.story("U1060")
def test_review_lists_every_piece_with_keep_edit_delete(login):
    club = _new_club(plans.PLUS, "plus-club")
    resp = _admin(club, login).get(_url(club, "starter_review"))
    assert resp.status_code == 200
    rows = resp.context["rows"]
    assert sorted(r["kind"] for r in rows) == sorted(
        ["downtime"] * 3
        + ["adventure", "quest", "map", "rumour", "goal", "shop"]
        + ["location"] * 3
    )
    html = resp.content.decode()
    for word in ("Keep", "Edit", "Delete", "The Old Watchtower", "The Mill", "Barrow Hill"):
        assert word in html


@pytest.mark.story("U1060")
def test_player_cannot_open_the_page(login, player, club):
    c = login(player)
    assert c.get(_url(club, "starter_review")).status_code in (302, 403, 404)
    assert c.get(_url(club, "starter_review")).status_code != 200


@pytest.mark.story("U1060")
def test_keep_clears_the_mark(login):
    club = _new_club(plans.FREE, "free-club")
    c = _admin(club, login)
    rumour = Rumour.objects.get(club=club)
    resp = c.post(_url(club, "starter_keep", "rumour", rumour.pk))
    assert resp.status_code == 302
    rumour.refresh_from_db()
    assert rumour.is_starter is False


@pytest.mark.story("U1060")
def test_delete_asks_once_then_removes(login):
    club = _new_club(plans.PLUS, "plus-club")
    c = _admin(club, login)
    loc = Location.objects.get(tile__map__club=club, name="The Mill")
    url = _url(club, "starter_delete", "location", loc.pk)
    assert c.get(url).status_code == 200
    assert Location.objects.filter(pk=loc.pk).exists()
    assert c.post(url).status_code == 302
    assert not Location.objects.filter(pk=loc.pk).exists()


@pytest.mark.story("U1060")
def test_other_club_piece_is_not_reachable(login):
    club = _new_club(plans.FREE, "free-club")
    other = _new_club(plans.FREE, "other-club")
    c = _admin(club, login)
    theirs = Rumour.objects.get(club=other)
    assert c.post(_url(club, "starter_keep", "rumour", theirs.pk)).status_code == 404
    assert c.post(_url(club, "starter_delete", "rumour", theirs.pk)).status_code == 404


@pytest.mark.story("U1060")
def test_step_is_done_when_no_mark_is_left(club):
    labels = [r["label"] for r in step_rows(club)]
    assert "Look over your starter content" not in labels
    seed_starter_content(club)
    rows = {r["key"]: r for r in step_rows(club)}
    assert rows["starter"]["done"] is False
    Rumour.objects.update(is_starter=False)
    DowntimeAction.objects.update(is_starter=False)
    ClubGoal.objects.update(is_starter=False)
    Quest.objects.update(is_starter=False)
    HexMap.objects.update(is_starter=False)
    Location.objects.update(is_starter=False)
    assert {r["key"]: r for r in step_rows(club)}["starter"]["done"] is True


@pytest.mark.story("U1064")
def test_map_row_and_confirm_say_locations_go_too(login):
    club = _new_club(plans.PLUS, "plus-club")
    c = _admin(club, login)
    resp = c.get(_url(club, "starter_review"))
    text = "Deleting this map also deletes its 3 locations."
    assert text in resp.content.decode()
    hex_map = HexMap.objects.get(club=club)
    confirm = c.get(_url(club, "starter_delete", "map", hex_map.pk))
    assert text in confirm.content.decode()


@pytest.mark.story("U1064")
def test_rumour_note_after_map_delete(login):
    club = _new_club(plans.PLUS, "plus-club")
    c = _admin(club, login)
    rumour = Rumour.objects.get(club=club)
    before = c.get(_url(club, "starter_review"))
    assert "which is gone" not in before.content.decode()
    hex_map = HexMap.objects.get(club=club)
    resp = c.post(_url(club, "starter_delete", "map", hex_map.pk), follow=True)
    assert "Its 3 locations are gone too." in resp.content.decode()
    html = resp.content.decode()
    assert "It mentions The Old Watchtower, which is gone." in html
    edit = reverse("play_sessions:rumour_edit", args=[club.slug, rumour.pk])
    assert edit in html
    assert Rumour.objects.filter(pk=rumour.pk).exists()


@pytest.mark.story("U1064")
def test_free_club_rumour_has_no_note(login):
    club = _new_club(plans.FREE, "free-club")
    resp = _admin(club, login).get(_url(club, "starter_review"))
    assert "which is gone" not in resp.content.decode()


@pytest.mark.story("U1410")
def test_downtime_step_counts_starter_actions(club):
    seed_starter_content(club)
    assert DowntimeAction.objects.filter(club=club, is_starter=True).exists()
    assert {r["key"]: r for r in step_rows(club)}["downtime"]["done"] is True


@pytest.mark.story("U1279")
def test_review_lists_the_costly_starter_actions(login):
    club = _new_club(plans.PLUS, "costly-club")
    html = _admin(club, login).get(_url(club, "starter_review")).content.decode()
    assert "Night Watch on the Wall" in html
    assert "Guard the Salt Wagons" in html


def _shop_rows(club, login):
    c = _admin(club, login)
    return c, c.get(_url(club, "starter_review")).content.decode()


@pytest.mark.story("U1421")
def test_general_store_is_listed_with_keep_and_no_delete(login):
    club = _new_club(plans.FREE, "free-club")
    shop = Shop.objects.get(club=club)
    c, html = _shop_rows(club, login)
    assert "General Store" in html
    assert _url(club, "starter_keep", "shop", shop.pk) in html
    assert _url(club, "starter_delete", "shop", shop.pk) not in html
    assert c.get(_url(club, "starter_delete", "shop", shop.pk)).status_code == 404
    assert c.post(_url(club, "starter_delete", "shop", shop.pk)).status_code == 404
    assert Shop.objects.filter(pk=shop.pk).exists()


@pytest.mark.story("U1421")
def test_keep_clears_the_general_store_mark(login):
    club = _new_club(plans.FREE, "free-club")
    shop = Shop.objects.get(club=club)
    c, _ = _shop_rows(club, login)
    assert c.post(_url(club, "starter_keep", "shop", shop.pk)).status_code == 302
    shop.refresh_from_db()
    assert shop.is_starter is False
    assert (
        _url(club, "starter_keep", "shop", shop.pk)
        not in c.get(_url(club, "starter_review")).content.decode()
    )


@pytest.mark.story("U1421")
def test_old_club_shop_is_not_listed(login):
    club = _new_club(plans.FREE, "free-club")
    Shop.objects.filter(club=club).update(is_starter=False)
    _, html = _shop_rows(club, login)
    assert "General Store" not in html


def _marks(club):
    from accounts.starter_review import has_starter_marks

    return has_starter_marks(club)


@pytest.mark.story("U2350")
def test_keep_everything_clears_every_mark_and_finishes_the_step(login):
    club = _new_club(plans.PLUS, "plus-club")
    c = _admin(club, login)
    resp = c.post(_url(club, "starter_keep_all"))
    assert resp.status_code == 302
    assert not _marks(club)
    assert {r["key"]: r for r in step_rows(club)}["starter"]["done"] is True
    html = c.get(_url(club, "starter_review")).content.decode()
    assert "You have looked over all of it. Nothing is left to review." in html
    assert "Keep everything" not in html


@pytest.mark.story("U2350")
def test_keep_everything_after_some_rows_were_kept(login):
    club = _new_club(plans.PLUS, "plus-club")
    c = _admin(club, login)
    Location.objects.filter(tile__map__club=club).update(is_starter=False)
    Rumour.objects.filter(club=club).update(is_starter=False)
    left = len(starter_rows(club))
    resp = c.post(_url(club, "starter_keep_all"), follow=True)
    assert f"Kept {left} examples." in resp.content.decode()
    assert not _marks(club)


@pytest.mark.story("U2350")
def test_keep_everything_leaves_another_club_alone(login):
    club = _new_club(plans.FREE, "free-club")
    other = _new_club(plans.FREE, "other-club")
    _admin(club, login).post(_url(club, "starter_keep_all"))
    assert not _marks(club)
    assert _marks(other)


@pytest.mark.story("U2350")
def test_keep_everything_is_post_only_and_admin_only(login, player, club):
    seed_starter_content(club)
    assert login(player).post(_url(club, "starter_keep_all")).status_code in (302, 403, 404)
    assert _marks(club)
    owner_login = _admin(club, login)
    assert owner_login.get(_url(club, "starter_keep_all")).status_code == 405


@pytest.mark.story("U2350")
def test_htmx_keep_and_keep_all_return_the_list(login):
    club = _new_club(plans.FREE, "free-club")
    c = _admin(club, login)
    rumour = Rumour.objects.get(club=club)
    resp = c.post(_url(club, "starter_keep", "rumour", rumour.pk), HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    assert 'id="starter-list"' in resp.content.decode()
    assert "toast" in resp["HX-Trigger"]
    resp = c.post(_url(club, "starter_keep_all"), HTTP_HX_REQUEST="true")
    assert resp.status_code == 200
    assert "Nothing is left to review" in resp.content.decode()
    assert "toast" in resp["HX-Trigger"]
    assert not _marks(club)


@pytest.mark.story("U2350")
def test_page_confirm_names_the_count(login):
    club = _new_club(plans.FREE, "free-club")
    n = len(starter_rows(club))
    html = _admin(club, login).get(_url(club, "starter_review")).content.decode()
    assert f'hx-confirm="Keep all {n} examples?"' in html
