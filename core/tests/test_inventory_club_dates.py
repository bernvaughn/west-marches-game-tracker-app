"""Club dates across shopping, item exports, and print views."""

from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.urls import reverse

from ledger.services import Line, record
from shops.models import Rotation, Shop, ShopStock
from shops.seeding import seed_default_general_store

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2505")]


@pytest.fixture(
    params=[
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), date(2027, 1, 1)),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), date(2027, 1, 2)),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), date(2027, 1, 2)),
    ],
    ids=["evening", "after-midnight", "morning"],
)
def local_day(request, club):
    club.timezone, moment, expected = request.param
    club.save(update_fields=["timezone"])
    with patch("django.utils.timezone.now", return_value=moment):
        yield expected


def test_export_filename(club, club_admin_client, local_day):
    response = club_admin_client.get(reverse("items:sheet_export_csv", args=[club.slug]))
    assert f"items-{club.slug}-{local_day}.csv" in response["Content-Disposition"]


def test_store_opens_on_creation_day(club, local_day):
    seed_default_general_store(club)
    assert Rotation.objects.get(club=club, name="Always open").open_date == local_day


@pytest.fixture
def shop(club, item):
    shop = Shop.objects.create(club=club, name="Lantern", keeper_name="Marta")
    ShopStock.objects.create(shop=shop, item=item)
    return shop


def test_shop_closes_at_club_midnight(club, login, player, character, item, shop, local_day):
    last_day = date(2027, 1, 1)
    Rotation.objects.create(
        club=club, name="Market", open_date=last_day, close_date=last_day
    ).shops.add(shop)
    client = login(player)
    is_open = local_day == last_day
    picker = client.get(reverse("shops:sell_junk_pick", args=[club.slug]))
    sale_url = reverse("shops:sell_junk", args=[club.slug, shop.pk])
    assert picker.status_code == (302 if is_open else 200)
    assert client.get(sale_url).status_code == (200 if is_open else 404)
    index = client.get(reverse("items:index", args=[club.slug]))
    assert index.context["items"][0].for_sale == is_open
    detail = client.get(reverse("items:where_to_buy", args=[club.slug, item.pk]))
    assert bool(detail.context["offers"].shops) == is_open


def test_print_dates(club, club_admin_client, login, player, character, item, local_day):
    record(character, "award", [Line(item=item, quantity=1)])
    client = login(player)
    args = [club.slug, character.pk]
    loot = club_admin_client.get(
        reverse("items:loot_cards_print", args=[club.slug]), {f"qty_{item.pk}": 1}
    )
    assert loot.context["printed_on"] == local_day
    cards = client.get(reverse("characters:print_items", args=args))
    assert cards.context["printed_on"] == local_day
    single = client.get(reverse("characters:print_item", args=[*args, item.pk]), {"layout": "grid"})
    assert single.context["printed_on"] == local_day
    pack = client.get(reverse("characters:print_session_pack", args=args))
    assert pack.context["printed_on"] == pack.context["sheet"]["printed_on"] == local_day
    sheet = client.get(reverse("play_tracker:table_sheet", args=args))
    assert sheet.context["sheet"]["printed_on"] == local_day
    batch = client.get(
        reverse("play_tracker:table_sheets_print", args=[club.slug]), {"characters": [character.pk]}
    )
    assert batch.context["sheets"][0]["printed_on"] == local_day


def test_page_query_counts(
    club, club_admin_client, login, player, character, item, shop, django_assert_num_queries
):
    record(character, "award", [Line(item=item, quantity=1)])
    Rotation.objects.create(club=club, name="Market", open_date=date(2000, 1, 1)).shops.add(shop)
    client = login(player)
    for name, count, args, params in [
        ("items:index", 39, [], {}),
        ("items:where_to_buy", 26, [item.pk], {}),
        ("items:loot_cards_print", 25, [], {f"qty_{item.pk}": 1}),
        ("items:sheet_export_csv", 4, [], {}),
        ("shops:sell_junk_pick", 8, [], {}),
        ("shops:sell_junk", 15, [shop.pk], {}),
        ("play_tracker:table_sheet", 29, [character.pk], {}),
        ("play_tracker:table_sheets_print", 31, [], {"characters": [character.pk]}),
        ("characters:print_items", 16, [character.pk], {}),
        ("characters:print_item", 16, [character.pk, item.pk], {"layout": "grid"}),
        ("characters:print_session_pack", 35, [character.pk], {}),
    ]:
        viewer = club_admin_client if name.startswith("items:") else client
        with django_assert_num_queries(count, info=name):
            response = viewer.get(reverse(name, args=[club.slug, *args]), params)
        assert response.status_code == (302 if name == "shops:sell_junk_pick" else 200)
