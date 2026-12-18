import csv
import io

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from items.models import Item
from items.sheet_columns import COLUMNS
from items.tests.factories import make_item_tag

pytestmark = [pytest.mark.django_db, pytest.mark.story("U591")]


def url(club, qs=""):
    return reverse("items:sheet_export_csv", args=[club.slug]) + qs


def body(response):
    return b"".join(response.streaming_content).decode("utf-8-sig")


def rows(response):
    return list(csv.reader(io.StringIO(body(response))))


def names(response):
    return [r[1] for r in rows(response)[1:]]


def test_admin_downloads_csv(club, club_admin_client):
    Item.objects.create(club=club, name="Rope", value_cp=100)
    r = club_admin_client.get(url(club))
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv; charset=utf-8"
    assert f"items-club-a-{timezone.localdate().isoformat()}.csv" in r["Content-Disposition"]
    out = rows(r)
    assert out[0] == list(COLUMNS)
    assert len(out) == 2


def test_gm_player_forbidden_anonymous_redirected(club, game_master, player, login, client):
    assert login(game_master).get(url(club)).status_code == 403
    assert login(player).get(url(club)).status_code == 403
    assert client.get(url(club)).status_code == 302


def test_every_page_exported(club, club_admin_client):
    Item.objects.bulk_create([Item(club=club, name=f"Item {i:03}") for i in range(60)])
    assert len(names(club_admin_client.get(url(club)))) == 60
    assert len(names(club_admin_client.get(url(club, "?page=2")))) == 60


def test_order_and_filters(club, club_admin_client):
    tag = make_item_tag(club, "fire")
    a = Item.objects.create(club=club, name="Alpha", magic_type="weapon")
    Item.objects.create(club=club, name="Beta")
    a.tags.set([tag])
    assert names(club_admin_client.get(url(club))) == ["Alpha", "Beta"]
    assert names(club_admin_client.get(url(club, "?q=bet"))) == ["Beta"]
    assert names(club_admin_client.get(url(club, f"?tag={tag.pk}"))) == ["Alpha"]
    assert names(club_admin_client.get(url(club, "?magic_type=weapon"))) == ["Alpha"]


def test_weight_order(club, club_admin_client):
    Item.objects.create(club=club, name="Heavy", weight_hundredth_lb=500)
    Item.objects.create(club=club, name="Light", weight_hundredth_lb=100)
    assert names(club_admin_client.get(url(club, "?weight=asc")))[:2] == ["Light", "Heavy"]
    assert names(club_admin_client.get(url(club, "?weight=desc")))[:2] == ["Heavy", "Light"]


def test_retired_only_on_request(club, club_admin_client):
    Item.objects.create(club=club, name="Old", retired=True)
    Item.objects.create(club=club, name="New")
    assert names(club_admin_client.get(url(club))) == ["New"]
    out = rows(club_admin_client.get(url(club, "?retired=1")))
    assert {r[1]: r[COLUMNS.index("retired")] for r in out[1:]} == {"Old": "yes", "New": "no"}


def test_text_is_guarded(club, club_admin_client):
    Item.objects.create(club=club, name="-5 rope", description='=HYPERLINK("x")')
    out = rows(club_admin_client.get(url(club)))[1]
    assert out[1] == "'-5 rope"
    assert out[COLUMNS.index("description")] == '\'=HYPERLINK("x")'


def test_other_club_hidden(club, other_club, club_admin_client, login):
    Item.objects.create(club=other_club, name="Secret", retired=True)
    assert names(club_admin_client.get(url(club, "?retired=1"))) == []
    from conftest import _member

    other_admin = _member(other_club, "oa@example.com", "OA", is_club_admin=True)
    assert login(other_admin).get(url(club)).status_code in (403, 404)


def count_queries(client, club):
    with CaptureQueriesContext(connection) as ctx:
        body(client.get(url(club)))
    return len(ctx)


def test_query_count_fixed(club, club_admin_client):
    tag = make_item_tag(club, "fire")

    def add(n, start):
        for i in range(n):
            Item.objects.create(club=club, name=f"I{start + i}").tags.set([tag])

    add(3, 0)
    count_queries(club_admin_client, club)  # warm caches
    small = count_queries(club_admin_client, club)
    add(117, 3)
    assert count_queries(club_admin_client, club) == small


def test_header_link(club, club_admin_client, game_master, login):
    r = club_admin_client.get(reverse("items:index", args=[club.slug]) + "?magic_type=weapon")
    html = r.content.decode()
    assert "Download CSV" in html
    assert "sheet/export.csv?magic_type=weapon" in html
    assert (
        "sheet/export.csv"
        not in login(game_master).get(reverse("items:index", args=[club.slug])).content.decode()
    )


@pytest.mark.story("U731")
def test_armor_columns_exported(club, club_admin_client):
    Item.objects.create(club=club, name="Mail", armor_base_ac=14, armor_dex="max2")
    out = rows(club_admin_client.get(url(club)))
    row = out[1]
    assert [row[COLUMNS.index(c)] for c in ("armor_base_ac", "armor_dex", "ac_bonus")] == [
        "14",
        "max2",
        "",
    ]
