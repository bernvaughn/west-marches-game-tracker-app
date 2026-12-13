from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.features import TOWN_FEATURES
from downtime.models import DowntimeAction
from ledger.services import Line, record
from player_characters.models import JunkMark
from quests.models import Quest, QuestCompletion
from shops.buildings import Building

pytestmark = pytest.mark.django_db


@pytest.mark.story("U237")
def test_town_title_and_shop_leave(login, player, club, shop, always_open):
    client = login(player)
    town = reverse("shops:index", args=[club.slug])
    page = client.get(town)
    assert page.status_code == 200
    body = page.content.decode()
    assert '<ul class="wm-street" aria-label="Town">' in body
    assert "<title>Town</title>" in body
    assert ">Town</h1>" in body
    shop_page = client.get(reverse("shops:detail", args=[club.slug, shop.pk]))
    assert f'href="{town}" aria-label="Leave the shop"' in shop_page.content.decode()


@pytest.mark.story("U240")
@pytest.mark.story("U241")
@pytest.mark.story("U252")
def test_town_buildings_follow_street_order_then_stalls(
    login, player, club, shop, always_open, character, item
):
    today = timezone.localdate()
    shop.street_position = 30
    shop.save(update_fields=["street_position"])
    actions = [
        DowntimeAction.objects.create(
            club=club, name=f"Work {i}", street_position=10 + i, building=Building.STABLE
        )
        for i in range(2)
    ]
    upcoming = DowntimeAction.objects.create(
        club=club, name="Future work", start_date=today + timedelta(days=1)
    )
    quests = [
        Quest.objects.create(club=club, name=f"Quest {i}", street_position=20 + i) for i in range(3)
    ]
    full = Quest.objects.create(club=club, name="Full quest", max_completions=1)
    QuestCompletion.objects.create(quest=full, character=character, date=today)
    ended = Quest.objects.create(club=club, name="Ended quest", end_date=today - timedelta(days=1))
    character.shop_open = True
    character.save(update_fields=["shop_open"])
    record(character, "award", [Line(item=item, quantity=1)])
    JunkMark.objects.create(character=character, item=item, quantity=1)

    client = login(player)
    town = reverse("shops:index", args=[club.slug])
    body = client.get(town).content.decode()
    expected = [
        (f"downtime-{action.pk}", reverse("downtime:play", args=[club.slug])) for action in actions
    ]
    expected += [
        (f"quest-{quest.pk}", reverse("quests:detail", args=[club.slug, quest.pk]))
        for quest in quests
    ]
    expected += [
        (f"shop-{shop.pk}", reverse("shops:detail", args=[club.slug, shop.pk])),
        ("cartographer", reverse("map:index", args=[club.slug])),
        ("graveyard", reverse("characters:fallen", args=[club.slug])),
        (f"stall-{character.pk}", reverse("shops:player_shop", args=[club.slug, character.pk])),
    ]

    positions = []
    for building_id, destination in expected:
        start = body.index(f'id="town-{building_id}"')
        positions.append(start)
        assert f'href="{destination}"' in body[start : body.index("</li>", start)]
    assert positions == sorted(positions)
    assert 'wm-building--stable" aria-hidden="true"' in body
    for building_id in (f"downtime-{upcoming.pk}", f"quest-{full.pk}", f"quest-{ended.pk}"):
        assert f'id="town-{building_id}"' not in body

    for tab in ("my_shops", "favorites"):
        body = client.get(town, {"tab": tab}).content.decode()
        for building_id, _ in expected[:5] + expected[6:8]:
            assert f'id="town-{building_id}"' not in body


@pytest.mark.story("U247")
@pytest.mark.story("U248")
@pytest.mark.story("U254")
def test_town_gate_and_building_gates(login, player, club, shop, always_open, club_features_off):
    quest = Quest.objects.create(club=club, name="Town quest")
    client = login(player)
    town = reverse("shops:index", args=[club.slug])
    club_features_off(club, "shops", "map", "graveyard")
    page = client.get(town)
    assert page.status_code == 200
    body = page.content.decode()
    assert f'id="town-quest-{quest.pk}"' in body
    assert 'id="town-cartographer"' not in body
    assert 'id="town-graveyard"' not in body
    assert f'id="town-shop-{shop.pk}"' not in body
    home = client.get(reverse("club_home", args=[club.slug]), follow=True)
    assert f'href="{town}"' in home.content.decode()
    detail = reverse("shops:detail", args=[club.slug, shop.pk])
    assert client.get(detail).status_code == 404

    club_features_off(club, *TOWN_FEATURES)
    assert client.get(town).status_code == 404
    home = client.get(reverse("club_home", args=[club.slug]), follow=True)
    assert f'href="{town}"' not in home.content.decode()


@pytest.mark.browser
@pytest.mark.story("U254")
def test_town_wraps_and_tabs_in_street_order(live_server, login, player, club):
    from playwright.sync_api import sync_playwright

    for i in range(5):
        Quest.objects.create(club=club, name=f"Quest {i} with a long name", street_position=i + 1)
    town = reverse("shops:index", args=[club.slug])
    session_id = login(player).cookies["sessionid"].value

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            context = browser.new_context(viewport={"width": 390, "height": 844})
            context.add_cookies(
                [{"name": "sessionid", "value": session_id, "url": live_server.url}]
            )
            page = context.new_page()
            page.goto(f"{live_server.url}{town}")
            street = page.locator(".wm-street")
            links = street.locator("a.wm-street-link").all()
            assert len(links) == 7

            assert page.evaluate(
                "document.documentElement.scrollWidth === document.documentElement.clientWidth"
            )
            positions = [
                link.evaluate("(el) => [el.parentElement.offsetTop, el.parentElement.offsetLeft]")
                for link in links
            ]
            assert positions == sorted(positions)
            assert positions[0][0] < positions[-1][0]

            links[0].focus()
            for link in links[1:]:
                page.keyboard.press("Tab")
                assert link.evaluate("(el) => el === document.activeElement")
        finally:
            browser.close()
