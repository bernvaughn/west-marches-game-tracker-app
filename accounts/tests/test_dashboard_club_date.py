"""Dashboard availability follows the club's midnight."""

from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.urls import reverse

from accounts.dashboard_ready import ready_quests
from accounts.features_open_work import open_work_counts
from shops.models import Rotation, Shop, ShopStock
from wishlist.models import WishlistEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2503")]


@pytest.mark.parametrize(
    ("zone", "moment", "last_day"),
    [
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), True),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), False),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), False),
    ],
)
def test_dashboard_quest_turnin_uses_club_day(
    club,
    character,
    player,
    login,
    item,
    give,
    quest,
    zone,
    moment,
    last_day,
    django_assert_max_num_queries,
):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    quest.start_date = date(2027, 1, 1)
    quest.end_date = date(2027, 1, 1)
    quest.save(update_fields=["start_date", "end_date"])
    give(character, item, 2)
    client = login(player)
    url = reverse("accounts:dashboard_quest_turnin", args=[club.slug, quest.pk])
    dashboard = reverse("accounts:player_dashboard", args=[club.slug])

    with patch("django.utils.timezone.now", return_value=moment):
        client.get(dashboard)
        with django_assert_max_num_queries(46):
            page = client.get(dashboard)
        with django_assert_max_num_queries(13 if last_day else 11):
            modal = client.get(url, HTTP_HX_REQUEST="true")
        assert modal.status_code == (200 if last_day else 404)
        assert page.status_code == 200
        assert (b"Turn in 1 quest" in page.content) == last_day
        assert ready_quests(club, character) == ([quest] if last_day else [])
        assert open_work_counts(club, "quests") == [("Open quests", int(last_day))]


def test_wishlist_and_open_work_agree_on_last_shop_evening(club, character, player, login, item):
    club.timezone = "America/New_York"
    club.save(update_fields=["timezone"])
    last_day = date(2027, 1, 1)
    shop = Shop.objects.create(club=club, name="Evening Market", keeper_name="Keeper")
    rotation = Rotation.objects.create(
        club=club, name="One day", open_date=last_day, close_date=last_day
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=1)
    WishlistEntry.objects.create(character=character, item=item)
    client = login(player)

    with patch("django.utils.timezone.now", return_value=datetime(2027, 1, 2, 1, tzinfo=UTC)):
        page = client.get(reverse("accounts:player_dashboard", args=[club.slug]))
        assert page.status_code == 200
        assert b"At Evening Market" in page.content
        assert ("Open shops", 1) in open_work_counts(club, "shops")
