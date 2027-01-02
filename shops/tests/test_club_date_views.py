from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.urls import reverse

from shops.models import Rotation


@pytest.fixture
def last_day(club, shop):
    rotation = Rotation.objects.create(
        club=club, name="Winter", open_date=date(2026, 1, 1), close_date=date(2027, 1, 1)
    )
    rotation.shops.add(shop)
    return rotation


@pytest.mark.story("U2502")
@pytest.mark.parametrize(
    "zone, moment, is_open",
    [
        ("America/New_York", datetime(2027, 1, 2, 1, tzinfo=UTC), True),
        ("America/New_York", datetime(2027, 1, 2, 5, 1, tzinfo=UTC), False),
        ("Asia/Tokyo", datetime(2027, 1, 1, 23, tzinfo=UTC), False),
    ],
)
def test_shop_rotation_uses_club_date(
    club,
    shop,
    last_day,
    stock,
    rich_character,
    enchantment_line,
    plus_one_longsword,
    login,
    player,
    club_admin,
    zone,
    moment,
    is_open,
):
    club.timezone = zone
    club.save(update_fields=["timezone"])
    with patch("django.utils.timezone.now", return_value=moment):
        client = login(player)
        street = client.get(reverse("shops:index", args=[club.slug]))
        assert (shop in [lot.shop for lot in street.context["lots"]]) == is_open
        for name, args in [
            ("detail", []),
            ("buy", [stock.pk]),
            ("sell_item", [stock.item_id]),
            ("enchant", [enchantment_line.pk]),
            ("remove_enchantment", [plus_one_longsword.pk]),
        ]:
            url = reverse(f"shops:{name}", args=[club.slug, shop.pk, *args])
            response = client.get(url, HTTP_HX_REQUEST="true")
            assert response.status_code == (200 if is_open else 404), name

        admin = login(club_admin)
        manage = admin.get(reverse("shops:manage_list", args=[club.slug]))
        assert manage.context["rows"] == [(shop, is_open)]
        editor = admin.get(reverse("shops:street_editor", args=[club.slug]))
        assert (str(shop.pk) in editor.context["is_open_by_shop_id"]) == is_open
        rotations = admin.get(reverse("shops:rotation_list", args=[club.slug]))
        assert rotations.context["rows"][0][2] == ("Open" if is_open else "Closed")


@pytest.mark.story("U2502")
def test_shop_page_queries(
    club,
    shop,
    always_open,
    stock,
    rich_character,
    login,
    player,
    club_admin,
    django_assert_num_queries,
):
    client = login(player)
    admin = login(club_admin)
    # Warm the page caches before comparing against the original query counts.
    for user, name, args, count in [
        (client, "index", [], 23),
        (client, "detail", [shop.pk], 29),
        (admin, "manage_list", [], 25),
        (admin, "street_editor", [], 32),
        (admin, "rotation_list", [], 25),
    ]:
        url = reverse(f"shops:{name}", args=[club.slug, *args])
        user.get(url)
        with django_assert_num_queries(count):
            assert user.get(url).status_code == 200
