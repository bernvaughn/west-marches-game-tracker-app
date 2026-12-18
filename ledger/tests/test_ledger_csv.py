"""Tests for the ledger CSV export (U592)."""

import csv
import io

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from ledger.services import Line, record
from player_characters.models import Character

pytestmark = [pytest.mark.story("U592"), pytest.mark.django_db]


def url(club):
    return reverse("ledger:export_csv", args=[club.slug])


def body(response):
    return b"".join(response.streaming_content).decode("utf-8-sig")


def rows(response):
    return list(csv.reader(io.StringIO(body(response))))


def test_admin_gets_csv(login, club_admin, club, character, item):
    record(character, "award", [Line(coins=250), Line(item=item, quantity=2)], note="loot")
    record(character, "purchase", [Line(coins=-250)], note="spend")
    r = login(club_admin).get(url(club))
    assert r.status_code == 200
    assert r["Content-Type"].startswith("text/csv")
    today = timezone.localdate().isoformat()
    assert f'filename="ledger-{club.slug}-{today}.csv"' in r["Content-Disposition"]
    data = rows(r)
    assert data[0][0] == "entry_id"
    assert len(data) == 4
    by = {(row[4], row[6]): row for row in data[1:]}
    assert by[("award", "")][8] == "2.50"
    assert by[("award", item.name)][7] == "2"
    assert by[("purchase", "")][8] == "-2.50"
    assert data[1][2] == character.name
    assert data[1][9] == "System"
    assert data[1][10] == "no"


@pytest.mark.parametrize("who", ["game_master", "player"])
def test_non_admin_forbidden(request, login, club, who):
    user = request.getfixturevalue(who)
    assert login(user).get(url(club)).status_code == 403


def test_other_club_rows_absent(login, club_admin, club, other_club, character, other_player):
    owner = other_player.memberships.create(club=other_club)
    foreign = Character.objects.create(club=other_club, owner=owner, name="Zed")
    record(foreign, "award", [Line(coins=100)], note="foreign")
    record(character, "award", [Line(coins=100)], note="mine")
    text = body(login(club_admin).get(url(club)))
    assert "mine" in text
    assert "foreign" not in text
    assert "Zed" not in text


def test_filters_apply(login, club_admin, club, character):
    record(character, "award", [Line(coins=100)], note="a-note")
    record(character, "purchase", [Line(coins=-50)], note="p-note")
    c = login(club_admin)
    data = rows(c.get(url(club), {"kind": "purchase"}))
    assert [r[5] for r in data[1:]] == ["p-note"]
    future = (timezone.localdate() + timezone.timedelta(days=5)).isoformat()
    assert len(rows(c.get(url(club), {"date_from": future}))) == 1


def test_bad_filter_is_400(login, club_admin, club):
    r = login(club_admin).get(url(club), {"date_from": "bad"})
    assert r.status_code == 400
    assert r["Content-Type"].startswith("text/plain")


def test_formula_note_guarded(login, club_admin, club, character):
    record(character, "award", [Line(coins=100)], note="=SUM(A1)")
    data = rows(login(club_admin).get(url(club)))
    assert data[1][5] == "'=SUM(A1)"


def test_query_count_is_fixed(login, club_admin, club, character):
    c = login(club_admin)

    def count():
        with CaptureQueriesContext(connection) as ctx:
            body(c.get(url(club)))
        return len(ctx)

    record(character, "award", [Line(coins=100)])
    count()  # warm caches
    one = count()
    for _ in range(5):
        record(character, "award", [Line(coins=100)])
    assert count() == one


def test_page_link(login, club_admin, game_master, club, character):
    record(character, "award", [Line(coins=100)])
    page = reverse("ledger:index", args=[club.slug])
    html = login(club_admin).get(page, {"kind": "award"}).content.decode()
    assert "Download CSV" in html
    assert "export.csv?kind=award" in html
    assert "Download CSV" not in login(game_master).get(page).content.decode()
