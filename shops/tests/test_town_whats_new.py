import re
from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from downtime.models import DowntimeAction
from quests.models import Quest
from shops.models import Rotation, Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1007")]

TODAY = timezone.localdate


def town(club):
    return reverse("shops:index", args=[club.slug])


@pytest.fixture
def visited(club, player, login):
    """A player whose last visit before today was ten days ago."""
    Membership.objects.filter(user=player, club=club).update(
        last_seen=timezone.now() - timedelta(days=10)
    )
    return login(player)


def make_shop(club, name, open_offset, close_offset=None):
    today = TODAY()
    shop = Shop.objects.create(club=club, name=name)
    rotation = Rotation.objects.create(
        club=club,
        name=f"R {name}",
        open_date=today + timedelta(days=open_offset),
        close_date=None if close_offset is None else today + timedelta(days=close_offset),
    )
    rotation.shops.add(shop)
    return shop


def lot_html(body, name):
    match = re.search(r'<li id="[^"]*" class="wm-street-lot.*?</li>', body, re.S)
    for match in re.finditer(r'<li id="[^"]*" class="wm-street-lot.*?</li>', body, re.S):
        if f">{name}</span>" in match.group(0):
            return match.group(0)
    raise AssertionError(f"no lot for {name}")


def badge_texts(lot):
    return re.findall(r'data-whats-new="(\w+)"', lot)


def test_new_shop_quest_and_downtime_show_new(club, visited):
    make_shop(club, "Fresh Shop", -2)
    Quest.objects.create(club=club, name="Fresh Quest", start_date=TODAY() - timedelta(days=2))
    DowntimeAction.objects.create(
        club=club, name="Fresh Work", start_date=TODAY() - timedelta(days=2)
    )
    body = visited.get(town(club)).content.decode()
    for name in ("Fresh Shop", "Fresh Quest", "Fresh Work"):
        lot = lot_html(body, name)
        assert badge_texts(lot) == ["new"]
        assert 'class="visually-hidden">Status: </span>New' in lot
        assert lot.index("whats-new-badge") < lot.index("</span>\n    </a>")


def test_nothing_is_new_without_an_earlier_visit(club, player, login):
    make_shop(club, "Fresh Shop", -2)
    body = login(player).get(town(club)).content.decode()
    assert "whats-new-badge" not in body


def test_old_shop_is_not_new(club, visited):
    make_shop(club, "Old Shop", -30)
    assert "whats-new-badge" not in visited.get(town(club)).content.decode()


@pytest.mark.parametrize(
    "days,label",
    [(0, "Ends today"), (1, "Ends tomorrow"), (7, "Ends in 7 days")],
)
def test_ending_labels(club, visited, days, label):
    make_shop(club, "Closing Shop", -30, days)
    Quest.objects.create(club=club, name="Closing Quest", end_date=TODAY() + timedelta(days=days))
    DowntimeAction.objects.create(
        club=club, name="Closing Work", end_date=TODAY() + timedelta(days=days)
    )
    body = visited.get(town(club)).content.decode()
    for name in ("Closing Shop", "Closing Quest", "Closing Work"):
        lot = lot_html(body, name)
        assert badge_texts(lot) == ["ending"]
        assert label in lot
        assert f', {label}"' in lot


def test_eight_days_gives_no_ending_badge(club, visited):
    make_shop(club, "Far Shop", -30, 8)
    body = visited.get(town(club)).content.decode()
    lot = lot_html(body, "Far Shop")
    assert badge_texts(lot) == []
    assert "wm-leave-note" in lot


def test_ending_wins_over_new_and_one_badge_per_lot(club, visited):
    make_shop(club, "Both Shop", -1, 2)
    body = visited.get(town(club)).content.decode()
    lot = lot_html(body, "Both Shop")
    assert badge_texts(lot) == ["ending"]


def test_open_rotation_without_close_date_has_no_ending(club, visited):
    make_shop(club, "Endless Shop", -30)
    assert "whats-new-badge" not in visited.get(town(club)).content.decode()


def test_undated_old_row_is_never_new(club, visited):
    Quest.objects.create(club=club, name="Undated Quest")
    Quest.objects.filter(name="Undated Quest").update(created=None)
    assert "whats-new-badge" not in visited.get(town(club)).content.decode()


def test_ending_shop_drops_leave_note_but_keeps_closing_ribbon(club, visited):
    make_shop(club, "Closing Shop", -30, 2)
    lot = lot_html(visited.get(town(club)).content.decode(), "Closing Shop")
    assert "wm-leave-note" not in lot
    assert "Closing soon" in lot


def test_badge_count_does_not_grow_with_lots(club, visited):
    def count():
        visited.get(town(club))  # warm caches
        with CaptureQueriesContext(connection) as queries:
            assert visited.get(town(club)).status_code == 200
        return len(queries)

    make_shop(club, "Shop 0", -1, 3)
    Quest.objects.create(club=club, name="Quest 0", end_date=TODAY() + timedelta(days=2))
    DowntimeAction.objects.create(club=club, name="Work 0", end_date=TODAY() + timedelta(days=2))
    one = count()
    for i in range(1, 4):
        make_shop(club, f"Shop {i}", -1, 3)
        Quest.objects.create(club=club, name=f"Quest {i}", end_date=TODAY() + timedelta(days=2))
        DowntimeAction.objects.create(
            club=club, name=f"Work {i}", end_date=TODAY() + timedelta(days=2)
        )
    assert count() <= one + 3  # per-lot costs already on main, none from badges


@pytest.mark.browser
def test_badged_lots_fit_their_street_row(club, player, live_server):
    from django.test import Client
    from playwright.sync_api import sync_playwright

    make_shop(club, "A Long Named Shop For Badges", -30, 2)
    Quest.objects.create(club=club, name="A Long Named Quest", end_date=TODAY() + timedelta(days=1))
    DowntimeAction.objects.create(club=club, name="A Long Named Work", end_date=TODAY())
    client = Client()
    client.force_login(player)
    session = client.cookies["sessionid"].value
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width in (390, 1280):
                context = browser.new_context(viewport={"width": width, "height": 800})
                context.add_cookies(
                    [{"name": "sessionid", "value": session, "url": live_server.url}]
                )
                page = context.new_page()
                page.goto(live_server.url + town(club))
                page.wait_for_load_state("networkidle")
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
                )
                lots = page.query_selector_all("li.wm-street-lot")
                badged = [lot for lot in lots if lot.query_selector(".whats-new-badge")]
                assert len(badged) == 3
                for lot in badged:
                    row = lot.evaluate_handle("el => el.closest('ul')").as_element().bounding_box()
                    box = lot.bounding_box()
                    badge = lot.query_selector(".whats-new-badge").bounding_box()
                    assert box["x"] >= row["x"] - 1
                    assert box["x"] + box["width"] <= row["x"] + row["width"] + 1
                    assert badge["x"] + badge["width"] <= box["x"] + box["width"] + 1
                context.close()
        finally:
            browser.close()


@pytest.mark.story("U1024")
def test_never_visited_member_sees_new_since_joining(club, player, login):
    Membership.objects.filter(user=player, club=club).update(last_seen=None)
    Membership.objects.filter(user=player, club=club).update(
        created=timezone.now() - timedelta(days=10)
    )
    make_shop(club, "Fresh Shop", -1)
    lot = lot_html(login(player).get(town(club)).content.decode(), "Fresh Shop")
    assert badge_texts(lot) == ["new"]
