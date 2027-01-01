import datetime

import pytest
from django.urls import reverse

from accounts.models import Membership
from map.models import FoundMark, HexMap, Location, Tile
from play_sessions.models import Rumour, RumourInterest
from quests.models import Quest

pytestmark = pytest.mark.django_db


def _loc(club, name="Zorblax Keep"):
    hex_map = HexMap.objects.create(club=club, name=f"Map {name}")
    tile = Tile.objects.create(map=hex_map, q=3, r=-2)
    return Location.objects.create(tile=tile, name=name)


def _url(club, name, *args):
    return reverse(f"play_sessions:{name}", args=[club.slug, *args])


def _mem(user, club):
    return Membership.objects.get(user=user, club=club)


@pytest.mark.story("U521")
def test_gm_posts_rumour(club, game_master, login):
    loc = _loc(club)
    resp = login(game_master).post(
        _url(club, "rumour_create"), {"text": "Strange\nlights", "location": loc.pk}
    )
    assert resp.status_code == 302
    r = Rumour.objects.get(club=club)
    assert r.text == "Strange lights"
    assert r.created_by == game_master
    assert r.location == loc


@pytest.mark.story("U521")
def test_rumour_edit_renders_textarea(club, game_master, login):
    r = Rumour.objects.create(club=club, text="Lights burn in the Sunken Shrine after dark.")
    body = login(game_master).get(_url(club, "rumour_edit", r.pk)).content.decode()
    assert '<textarea name="text"' in body
    assert 'maxlength="140"' in body


@pytest.mark.story("U521")
def test_admin_edits_and_gm_closes_reopens(club, club_admin, game_master, login):
    r = Rumour.objects.create(club=club, text="Old")
    login(club_admin).post(_url(club, "rumour_edit", r.pk), {"text": "New"})
    r.refresh_from_db()
    assert r.text == "New"
    gm = login(game_master)
    gm.post(_url(club, "rumour_close", r.pk))
    r.refresh_from_db()
    assert r.closed
    gm.post(_url(club, "rumour_reopen", r.pk))
    r.refresh_from_db()
    assert not r.closed


@pytest.mark.story("U521")
def test_player_forbidden_to_manage(club, player, login):
    r = Rumour.objects.create(club=club, text="Hook")
    c = login(player)
    assert c.get(_url(club, "rumour_create")).status_code == 403
    assert c.post(_url(club, "rumour_create"), {"text": "x"}).status_code == 403
    assert c.post(_url(club, "rumour_edit", r.pk), {"text": "x"}).status_code == 403
    assert c.post(_url(club, "rumour_close", r.pk)).status_code == 403
    assert c.post(_url(club, "rumour_reopen", r.pk)).status_code == 403
    assert Rumour.objects.count() == 1


@pytest.mark.story("U521")
def test_other_club_rumour_is_404(club, other_club, game_master, player, login):
    r = Rumour.objects.create(club=other_club, text="Theirs")
    gm = login(game_master)
    assert gm.post(_url(club, "rumour_edit", r.pk), {"text": "x"}).status_code == 404
    assert gm.post(_url(club, "rumour_close", r.pk)).status_code == 404
    assert login(player).post(_url(club, "rumour_interest", r.pk), {"want": "1"}).status_code == 404


@pytest.mark.story("U521")
def test_form_rejects_other_club_location(club, other_club, game_master, login):
    foreign = _loc(other_club, "Elsewhere")
    resp = login(game_master).post(
        _url(club, "rumour_create"), {"text": "x", "location": foreign.pk}
    )
    assert resp.status_code == 200
    assert not Rumour.objects.exists()


@pytest.mark.story("U522")
def test_interest_toggle_is_idempotent(club, player, login):
    r = Rumour.objects.create(club=club, text="Hook")
    c = login(player)
    url = _url(club, "rumour_interest", r.pk)
    assert "I want to go there" in c.get(_url(club, "rumour_board")).content.decode()
    c.post(url, {"want": "1"})
    c.post(url, {"want": "1"})
    assert RumourInterest.objects.filter(rumour=r).count() == 1
    assert "You want to go there – undo" in c.get(_url(club, "rumour_board")).content.decode()
    c.post(url, {"want": "0"})
    assert c.post(url, {"want": "0"}).status_code == 302
    assert not RumourInterest.objects.exists()
    assert c.post(url, {"want": "x"}).status_code == 400
    assert c.get(url).status_code == 405


@pytest.mark.story("U2453")
def test_player_and_gm_see_count_and_names(club, player, game_master, login):
    r = Rumour.objects.create(club=club, text="Hook")
    RumourInterest.objects.create(rumour=r, membership=_mem(player, club))
    for user in (game_master, player):
        body = login(user).get(_url(club, "rumour_board")).content.decode()
        assert "1 interested: Player" in body


@pytest.mark.story("U2453")
def test_names_sorted_and_shared_between_players(club, player, game_master, club_admin, login):
    r = Rumour.objects.create(club=club, text="Hook")
    for user in (player, club_admin):
        RumourInterest.objects.create(rumour=r, membership=_mem(user, club))
    body = login(player).get(_url(club, "rumour_board")).content.decode()
    names = sorted([str(player), str(club_admin)])
    assert f"2 interested: {', '.join(names)}" in body


@pytest.mark.story("U2453")
def test_no_interest_says_nobody_yet(club, player, login):
    Rumour.objects.create(club=club, text="Hook")
    body = login(player).get(_url(club, "rumour_board")).content.decode()
    assert "Nobody yet" in body
    assert "0 interested" not in body


@pytest.mark.story("U2453")
def test_deactivated_member_not_counted_or_named(club, player, game_master, login):
    r = Rumour.objects.create(club=club, text="Hook")
    m = _mem(player, club)
    RumourInterest.objects.create(rumour=r, membership=m)
    m.deactivated_at = datetime.datetime.now(datetime.UTC)
    m.save()
    body = login(game_master).get(_url(club, "rumour_board")).content.decode()
    assert "Nobody yet" in body
    assert "1 interested" not in body


@pytest.mark.story("U2453")
def test_htmx_swap_updates_interest_line(club, player, login):
    r = Rumour.objects.create(club=club, text="Hook")
    c = login(player)
    url = _url(club, "rumour_interest", r.pk)
    body = c.post(url, {"want": "1"}, HTTP_HX_REQUEST="true").content.decode()
    assert "1 interested: Player" in body
    body = c.post(url, {"want": "0"}, HTTP_HX_REQUEST="true").content.decode()
    assert "Nobody yet" in body


@pytest.mark.story("U522")
def test_closed_hidden_from_players(club, player, game_master, login):
    r = Rumour.objects.create(club=club, text="Gone hook", closed=True)
    RumourInterest.objects.create(rumour=r, membership=_mem(player, club))
    assert "Gone hook" not in login(player).get(_url(club, "rumour_board")).content.decode()
    assert "Gone hook" in login(game_master).get(_url(club, "rumour_board")).content.decode()
    assert login(player).post(_url(club, "rumour_interest", r.pk), {"want": "0"}).status_code == 404
    assert RumourInterest.objects.count() == 1


@pytest.mark.story("U522")
def test_hidden_location_not_in_html(club, player, character, login):
    loc = _loc(club)
    Rumour.objects.create(club=club, text="Hook", location=loc)
    body = login(player).get(_url(club, "rumour_board")).content.decode()
    assert "Somewhere you have not found yet" in body
    assert loc.name not in body
    assert f"location/{loc.pk}/" not in body
    assert "/tile/3/-2/" not in body


@pytest.mark.story("U522")
def test_found_location_shown_and_map_off(club, player, character, login, club_features_off):
    loc = _loc(club)
    Rumour.objects.create(club=club, text="Hook", location=loc)
    FoundMark.objects.create(location=loc, character=character)
    c = login(player)
    body = c.get(_url(club, "rumour_board")).content.decode()
    assert loc.name in body
    assert "/tile/3/-2/" in body
    club_features_off(club, "map")
    body = c.get(_url(club, "rumour_board")).content.decode()
    assert loc.name not in body
    assert "Somewhere you have not found yet" in body


@pytest.mark.story("U522")
def test_quest_visibility(club, player, login, club_features_off):
    today = datetime.date.today()
    live = Quest.objects.create(club=club, name="Livequest")
    future = Quest.objects.create(
        club=club, name="Futurequest", start_date=today + datetime.timedelta(days=30)
    )
    ended = Quest.objects.create(
        club=club, name="Endedquest", end_date=today - datetime.timedelta(days=30)
    )
    for q in (live, future, ended):
        Rumour.objects.create(club=club, text=f"Hook {q.pk}", quest=q)
    c = login(player)
    body = c.get(_url(club, "rumour_board")).content.decode()
    assert "Livequest" in body
    assert "Futurequest" not in body
    assert "Endedquest" not in body
    club_features_off(club, "quests")
    assert "Livequest" not in c.get(_url(club, "rumour_board")).content.decode()


@pytest.mark.story("U521")
def test_calendar_links_to_board(club, player, login):
    body = login(player).get(_url(club, "calendar")).content.decode()
    assert _url(club, "rumour_board") in body


@pytest.mark.story("U580")
def test_side_menu_links_rumour_board(club, player, login):
    body = (
        login(player).get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    )
    menu = body[body.index('id="site-menu"') :]
    assert _url(club, "rumour_board") in menu
    assert "Rumors" in menu


@pytest.mark.story("U580")
def test_side_menu_hides_rumours_when_sessions_off(club, player, login):
    from accounts.features import set_feature

    set_feature(club, "sessions", False)
    body = (
        login(player).get(reverse("accounts:player_dashboard", args=[club.slug])).content.decode()
    )
    menu = body[body.index('id="site-menu"') :]
    assert _url(club, "rumour_board") not in menu


def _board(club):
    return _url(club, "rumour_board")


@pytest.mark.story("U723")
def test_empty_board_player_sees_calendar_link(club, player, login):
    html = login(player).get(_board(club)).content.decode()
    panel = html[html.index('class="wm-empty"') :]
    assert "Rumors are short hooks" in panel
    assert "See upcoming sessions" in panel
    assert f'href="{_url(club, "calendar")}"' in panel
    assert "Post a rumor" not in html
    assert "No rumors yet." not in html


@pytest.mark.story("U723")
def test_empty_board_gm_sees_post_link(club, game_master, login):
    html = login(game_master).get(_board(club)).content.decode()
    panel = html[html.index('class="wm-empty"') :]
    assert "Rumors are short hooks" in panel
    assert f'href="{_url(club, "rumour_create")}"' in panel
    assert "See upcoming sessions" not in html


@pytest.mark.story("U968")
def test_htmx_interest_swaps_row_and_toasts(club, player, login):
    r = Rumour.objects.create(club=club, text="Hook")
    c = login(player)
    url = _url(club, "rumour_interest", r.pk)
    resp = c.post(url, {"want": "1"}, HTTP_HX_REQUEST="true")
    body = resp.content.decode()
    assert resp.status_code == 200
    assert body.count(f'<li class="list-group-item" id="rumour-{r.pk}"') == 1
    assert "<html" not in body
    assert 'aria-pressed="true"' in body
    assert f'data-wm-focus-key="rumour-interest-{r.pk}"' in body
    assert f'hx-post="{url}"' in body
    assert "You are interested in" in resp["HX-Trigger"]
    assert RumourInterest.objects.filter(rumour=r).count() == 1
    resp = c.post(url, {"want": "0"}, HTTP_HX_REQUEST="true")
    assert 'aria-pressed="false"' in resp.content.decode()
    assert "no longer interested" in resp["HX-Trigger"]
    assert not RumourInterest.objects.exists()


@pytest.mark.story("U968")
def test_plain_interest_post_redirects_to_row(club, player, login):
    r = Rumour.objects.create(club=club, text="Hook")
    resp = login(player).post(_url(club, "rumour_interest", r.pk), {"want": "1"})
    assert resp.status_code == 302
    assert resp["Location"].endswith(f"#rumour-{r.pk}")


@pytest.mark.story("U968")
def test_gm_board_closed_row_uses_shared_template(club, game_master, login):
    r = Rumour.objects.create(club=club, text="Old hook", closed=True)
    body = login(game_master).get(_url(club, "rumour_board")).content.decode()
    assert f'id="rumour-{r.pk}"' in body
    assert _url(club, "rumour_reopen", r.pk) in body
