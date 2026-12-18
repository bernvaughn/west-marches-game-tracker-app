from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import invites, poster
from accounts.models import ClubPosterSettings, Membership
from play_sessions.models import PlaySession
from player_characters.models import Character
from player_items.models import PlayerItem

pytestmark = pytest.mark.story("U587")


def url(name, club, *args):
    return reverse(f"invites:{name}", args=[club.slug, *args])


@pytest.fixture
def link(club, club_admin):
    return invites.create_link(club, created_by=club_admin, label="Flyer")


def test_links_page_shows_poster_only_for_live(club, club_admin, login, link):
    off = invites.create_link(club, created_by=club_admin, label="Off")
    invites.disable_link(off)
    old = invites.create_link(club, created_by=club_admin, label="Old")
    type(old).objects.filter(pk=old.pk).update(expires_at=timezone.now() - timedelta(days=1))
    html = login(club_admin).get(url("links", club)).content.decode()
    assert url("link_poster", club, link.pk) in html
    assert url("link_poster", club, off.pk) not in html
    assert url("link_poster", club, old.pk) not in html


def test_poster_page(club, club_admin, login, link):
    r = login(club_admin).get(url("link_poster", club, link.pk))
    assert r.status_code == 200
    html = r.content.decode()
    assert club.name in html
    assert "Scan to ask to join" in html
    assert link.token in html
    assert url("link_qr", club, link.pk) in html
    assert "Numbers as of" in html
    for label in ("Players", "Characters", "Fallen characters", "Items found"):
        assert label in html
    assert "Sessions played" not in html.split('class="wm-poster"')[1]


def test_counts(club, club_admin, player):
    owner = Membership.objects.get(user=player, club=club)
    now = timezone.now()
    assert dict(poster.poster_numbers(club, ["top_level"])) == {"Highest level": 0}
    living = Character.objects.create(club=club, owner=owner, name="A", level=4)
    Character.objects.create(club=club, owner=owner, name="D", level=9, died_on=now.date())
    Character.objects.create(club=club, owner=owner, name="X", level=7, archived_at=now)
    PlayerItem.objects.create(
        club=club, character=living, name="Rope", name_key="rope", quantity=20
    )
    PlaySession.objects.create(club=club, title="Past", starts_at=now - timedelta(days=1))
    PlaySession.objects.create(
        club=club, title="Cancelled", starts_at=now - timedelta(days=2), cancelled=True
    )
    PlaySession.objects.create(club=club, title="Future", starts_at=now + timedelta(days=1))
    got = dict(poster.poster_numbers(club, poster.STAT_KEYS))
    assert got["Players"] == 2
    assert got["Characters"] == 1
    assert got["Fallen characters"] == 1
    assert got["Items found"] == 1
    assert got["Sessions played"] == 1
    assert got["Quests completed"] == 0
    assert got["Shops in town"] == 0
    assert got["Highest level"] == 4


def test_post_saves_and_updates(club, club_admin, login, link):
    c = login(club_admin)
    r = c.post(url("link_poster", club, link.pk), {"stats": ["shops", "top_level", "bogus"]})
    assert r.status_code == 302
    assert ClubPosterSettings.objects.get(club=club).stats == ["shops", "top_level"]
    html = c.get(url("link_poster", club, link.pk)).content.decode()
    poster_html = html.split('class="wm-poster"')[1]
    assert "Shops in town" in poster_html
    assert "Players" not in poster_html
    c.post(url("link_poster", club, link.pk), {"stats": ["players"]})
    assert ClubPosterSettings.objects.filter(club=club).count() == 1
    c.post(url("link_poster", club, link.pk), {})
    assert ClubPosterSettings.objects.get(club=club).stats == []
    html = c.get(url("link_poster", club, link.pk)).content.decode()
    assert "wm-poster-stats" not in html.split('class="wm-poster"')[1]


def test_player_forbidden(club, player, login, link):
    c = login(player)
    assert c.get(url("link_poster", club, link.pk)).status_code == 403
    assert c.post(url("link_poster", club, link.pk), {}).status_code == 403


def test_not_live_or_other_club_404(club, other_club, club_admin, login, link):
    c = login(club_admin)
    invites.disable_link(link)
    assert c.get(url("link_poster", club, link.pk)).status_code == 404
    live = invites.create_link(club, created_by=club_admin)
    type(live).objects.filter(pk=live.pk).update(expires_at=timezone.now() - timedelta(days=1))
    assert c.get(url("link_poster", club, live.pk)).status_code == 404
    other = invites.create_link(other_club, created_by=club_admin)
    assert c.get(url("link_poster", club, other.pk)).status_code == 404
