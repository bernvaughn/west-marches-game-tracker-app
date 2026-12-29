"""Wrap-up progress, award decisions and the manager's table overview."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import sync_playwright

from ledger.services import Line
from play_sessions.hooks_wrapup import wrapup_status
from play_sessions.models import PlaySession, SessionAttendance, SessionTable, TableUpdate
from play_sessions.table_updates import approve_update
from play_sessions.tables import table_link
from play_sessions.wrapup import WrapupData, save_wrapup
from player_characters.models import Character
from rewards.models import RewardMark


@pytest.fixture
def session(club, settings):
    settings.SESSION_REWARDS_START = timezone.now() - timedelta(days=30)
    return PlaySession.objects.create(
        club=club, title="Raid", starts_at=timezone.now() - timedelta(days=1)
    )


def seat(session, character, table=None):
    SessionAttendance.objects.create(session=session, character=character, played=True, table=table)


def pages(client, session):
    return [
        client.get(reverse("play_sessions:session_detail", args=[session.club.slug, session.pk])),
        client.get(reverse("club_home", args=[session.club.slug])),
    ]


@pytest.mark.story("U236601")
def test_three_tables_without_loot(login, session, game_master, character, other_player):
    client = login(game_master)
    seats = []
    for name in ("Ford", "Bridge", "Hill"):
        table = SessionTable.objects.create(session=session, name=name)
        hero = Character.objects.create(club=session.club, owner=character.owner, name=name)
        seat(session, hero, table)
        seats.append((table, hero))
    SessionTable.objects.create(session=session, name="Empty")
    last, _ = seats[-1]
    last.gm = other_player
    last.gm_is_guest = True
    last.save()
    overview = reverse("play_sessions:wrapup_tables", args=[session.club.slug, session.pk])
    # Even when the individual to-dos are closed, the guest table still needs approval.
    for _, char in seats:
        for kind in (RewardMark.Reward.LOOT, RewardMark.Reward.XP):
            RewardMark.objects.create(session=session, character=char, reward=kind)
    for i, (table, char) in enumerate(seats):
        data = WrapupData(xp={char: 50}, points={char: 1})
        if table == last:
            update = TableUpdate.objects.create(
                table=last,
                proposed_by=other_player,
                source=TableUpdate.Source.GUEST,
                status=TableUpdate.Status.PENDING,
            )
            for response in pages(client, session):
                html = response.content.decode()
                assert html.count("2 of 3 tables wrapped up") == 2
                assert html.count(table_link("wrapup", last)) >= 2
                assert overview in html
            summary = client.get(overview).content.decode()
            assert "Ready to review" in summary
            assert (
                reverse(
                    "play_sessions:table_update", args=[session.club.slug, session.pk, update.pk]
                )
                in summary
            )
            approve_update(update, game_master, data)
        else:
            save_wrapup(session, game_master, data, table=table)
            status = wrapup_status(session.club, session)
            for row in status["rows"]:
                if row["key"] in ("loot", "xp"):
                    assert not row["done"]
                    assert row["help"] == f"{i + 1} of 3 tables wrapped up"
    for response in pages(client, session):
        assert "5 of 5 done" in response.content.decode()
        assert "See wrap-up" in response.content.decode()


@pytest.mark.story("U236601")
@pytest.mark.parametrize("tracked", [True, False])
def test_no_loot(login, session, character, game_master, player, club_admin, settings, tracked):
    if not tracked:
        settings.SESSION_REWARDS_START = timezone.now()
    seat(session, character)
    args = [session.club.slug, session.pk]
    url = reverse("play_sessions:wrapup_no_loot", args=args)
    client = login(game_master)
    for page in pages(client, session):
        assert "No loot this session" in page.content.decode()
    assert login(player).post(url).status_code == 403
    assert not RewardMark.objects.filter(session=session).exists()
    assert client.get(url).status_code == 405
    home = reverse("club_home", args=[session.club.slug])
    assert client.post(url, {"next": home}).url == home
    assert (
        login(club_admin)
        .post(url, {"next": "https://example.org/"})
        .url.endswith("#section-wrapup")
    )
    assert (
        RewardMark.objects.get(session=session, character=character).reward
        == RewardMark.Reward.LOOT
    )
    rows = {r["key"]: r for r in wrapup_status(session.club, session)["rows"]}
    assert rows["loot"]["done"]
    if tracked:
        assert not rows["xp"]["done"]


@pytest.mark.story("U236602")
def test_overview(login, session, game_master, player, other_player, character, item):
    mine = SessionTable.objects.create(session=session, gm=game_master, name="Ford")
    guest = SessionTable.objects.create(
        session=session, gm=other_player, gm_is_guest=True, name="Hill"
    )
    seat(session, character, mine)
    save_wrapup(
        session,
        game_master,
        WrapupData(
            loot={character: [Line(coins=100), Line(item=item, quantity=2)]},
            xp={character: 75},
            points={character: 2},
        ),
        table=mine,
    )
    url = reverse("play_sessions:wrapup_tables", args=[session.club.slug, session.pk])
    manager = login(game_master)
    for row in wrapup_status(session.club, session)["rows"]:
        if row["key"] in ("loot", "xp"):
            assert row["done"] and row["url"] == url
    assert (
        manager.post(
            reverse("play_sessions:wrapup_no_loot", args=[session.club.slug, session.pk])
        ).status_code
        == 403
    )
    html = manager.get(url).content.decode()
    for value in (
        "Ford",
        "Hill",
        "Draft",
        "Done",
        "guest GM",
        character.name,
        "75 XP",
        item.name,
        "2 downtime points",
        table_link("wrapup", mine),
        table_link("wrapup", guest),
    ):
        assert value in html
    assert login(other_player).get(url).url == table_link("wrapup", guest)
    assert login(player).get(url).status_code == 403


@pytest.mark.story("U236602")
@pytest.mark.browser
@pytest.mark.django_db(transaction=True)
def test_overview_phone(live_server, login, session, game_master, character):
    table = SessionTable.objects.create(session=session, gm=game_master, name="A" * 90)
    seat(session, character, table)
    save_wrapup(session, game_master, WrapupData(xp={character: 10}), table=table)
    url = reverse("play_sessions:wrapup_tables", args=[session.club.slug, session.pk])
    SessionTable.objects.create(session=session, name="Tower")
    cookie = login(game_master).cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 375, "height": 800})
            page.context.add_cookies(
                [{"name": "sessionid", "value": cookie, "url": live_server.url}]
            )
            page.goto(live_server.url + url)
            assert page.get_by_text("10 XP", exact=False).is_visible()
            assert page.get_by_text("Tower", exact=True).is_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        finally:
            browser.close()
