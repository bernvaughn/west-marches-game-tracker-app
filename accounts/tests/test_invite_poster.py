from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts import invites, join_sheet, poster
from accounts.models import ClubPosterSettings, Membership
from downtime.models import DowntimeAction, DowntimeEntry
from play_sessions.models import PlaySession
from player_characters.models import Character
from player_items.models import PlayerItem
from quests.models import Quest
from shops.models import Shop

NEW = pytest.mark.story("U2473")
OLD = pytest.mark.story("U587")
pytestmark = OLD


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


def sheet_html(html):
    return html.split('class="wm-poster"')[1]


def full_club(club):
    a = DowntimeAction.objects.create(club=club, name="Fish")
    DowntimeEntry.objects.create(action=a, label="Found a coin")
    Quest.objects.create(club=club, name="Rats")
    Shop.objects.create(club=club, name="Emporium")
    return a


@NEW
def test_sheet_with_everything_on(club, club_admin, login, link):
    full_club(club)
    ClubPosterSettings.objects.create(club=club, tagline="Play with us", stats=["players"])
    PlaySession.objects.create(
        club=club, title="G", starts_at=timezone.now() + timedelta(days=3), location="The Inn"
    )
    r = login(club_admin).get(url("link_poster", club, link.pk))
    assert r.status_code == 200
    html = r.content.decode()
    assert "Print join sheet" in html
    sheet = sheet_html(html)
    assert club.name in sheet
    assert "Play with us" in sheet
    assert "Scan to join us" in sheet
    assert link.token in sheet
    assert url("link_qr", club, link.pk) in sheet
    assert "Your adventure keeps going between games" in sheet
    assert "<strong>Fish</strong>." in sheet
    assert "<strong>Rats</strong>." in sheet
    assert "<strong>Emporium</strong>." in sheet
    assert "Numbers as of" in sheet
    assert "Next game:" in sheet
    assert "The Inn" in sheet
    assert "Make your character when a club admin lets you in" in sheet


@NEW
def test_sheet_downtime_off_and_no_session(club, club_admin, login, link, club_features_off):
    full_club(club)
    club_features_off(club, "downtime")
    html = login(club_admin).get(url("link_poster", club, link.pk)).content.decode()
    sheet = sheet_html(html)
    assert "Go on small adventures" not in sheet
    assert "Small adventure to name" not in html
    assert "Finish quests" in sheet
    assert "Next game:" not in sheet
    assert "wm-poster-next" not in sheet


@NEW
def test_sheet_ended_saved_example_falls_back(club, club_admin, login, link):
    old = DowntimeAction.objects.create(
        club=club, name="Old", end_date=timezone.localdate() - timedelta(days=2)
    )
    DowntimeEntry.objects.create(action=old, label="x")
    full_club(club)
    join_sheet.save_choices(club, tagline="", examples={"downtime": old.pk})
    html = login(club_admin).get(url("link_poster", club, link.pk)).content.decode()
    assert "<strong>Fish</strong>." in sheet_html(html)
    assert "<strong>Old</strong>" not in html
    assert f'<option value="{old.pk}" selected' not in html


@NEW
def test_sheet_long_club_name(club, club_admin, login, link):
    club.name = "W" * 200
    club.save()
    html = login(club_admin).get(url("link_poster", club, link.pk)).content.decode()
    assert "wm-poster-title--long" in sheet_html(html)
    assert "W" * 200 in sheet_html(html)


@NEW
def test_sheet_for_each_approval_kind(club, club_admin, login):
    manual = invites.create_link(club, created_by=club_admin)
    auto = invites.create_link(club, created_by=club_admin, auto_approve=True)
    c = login(club_admin)
    m = sheet_html(c.get(url("link_poster", club, manual.pk)).content.decode())
    a = sheet_html(c.get(url("link_poster", club, auto.pk)).content.decode())
    assert "when a club admin lets you in" in m
    assert "Make your character</li>" in a
    assert "when a club admin lets you in" not in a


@NEW
def test_no_row_shows_no_numbers(club, club_admin, login, link):
    assert poster.chosen_keys(club) == []
    html = login(club_admin).get(url("link_poster", club, link.pk)).content.decode()
    assert "wm-poster-stats" not in sheet_html(html)
    assert "Numbers as of" not in sheet_html(html)


@NEW
def test_save_each_choice_and_reload(club, club_admin, login, link):
    a = full_club(club)
    q = Quest.objects.get(club=club)
    c = login(club_admin)
    r = c.post(
        url("link_poster", club, link.pk),
        {
            "tagline": "Hello there",
            "downtime": str(a.pk),
            "quests": str(q.pk),
            "shops": "hide",
            "stats": ["shops", "bogus"],
        },
    )
    assert r.status_code == 302
    assert join_sheet.choice(club, "downtime") == a.pk
    assert join_sheet.choice(club, "quests") == q.pk
    assert join_sheet.choice(club, "shops") == "hide"
    assert poster.chosen_keys(club) == ["shops"]
    html = c.get(url("link_poster", club, link.pk)).content.decode()
    assert "Join sheet saved." in html
    assert 'value="Hello there"' in html
    assert f'<option value="{a.pk}" selected' in html
    assert '<option value="hide" selected' in html
    assert "Emporium" not in sheet_html(html)


@NEW
def test_saved_numbers_survive_other_choices(club, club_admin, login, link):
    poster.save_keys(club, ["items"])
    c = login(club_admin)
    c.post(url("link_poster", club, link.pk), {"tagline": "x", "stats": ["items"]})
    assert poster.chosen_keys(club) == ["items"]
    assert ClubPosterSettings.objects.get(club=club).tagline == "x"
    c.post(url("link_poster", club, link.pk), {"tagline": "y"})
    assert poster.chosen_keys(club) == []
    assert ClubPosterSettings.objects.get(club=club).tagline == "y"


@NEW
def test_warning_only_when_link_expires_first(club, club_admin, login, link):
    c = login(club_admin)
    type(link).objects.filter(pk=link.pk).update(expires_at=timezone.now() + timedelta(days=2))
    PlaySession.objects.create(club=club, title="G", starts_at=timezone.now() + timedelta(days=3))
    html = c.get(url("link_poster", club, link.pk)).content.decode()
    assert "This link stops working" in html
    assert "Make a new link before you print." in html
    assert "This link stops working" not in sheet_html(html)
    PlaySession.objects.all().delete()
    PlaySession.objects.create(club=club, title="G", starts_at=timezone.now() + timedelta(days=1))
    html = c.get(url("link_poster", club, link.pk)).content.decode()
    assert "This link stops working" not in html


@pytest.mark.story("U2513")
def test_early_admin_pick_warns_only_in_settings(club, club_admin, login, link):
    now = timezone.now()
    end = now.date() + timedelta(days=2)
    short = Quest.objects.create(club=club, name="Short", end_date=end)
    Quest.objects.create(club=club, name="Long", end_date=end + timedelta(days=10))
    PlaySession.objects.create(club=club, title="Game", starts_at=now + timedelta(days=7))
    page = url("link_poster", club, link.pk)
    client = login(club_admin)
    html = client.get(page).content.decode()
    assert "<strong>Long</strong>" in sheet_html(html)
    assert "before the next game" not in html

    response = client.post(page, {"quests": short.pk}, follow=True)
    html = response.content.decode()
    note = f"Short ends on {end:%B} {end.day}, {end.year}, before the next game."
    assert note in html.split('<section class="wm-poster">')[0]
    assert note not in sheet_html(html)
    assert "<strong>Short</strong>" in sheet_html(html)
