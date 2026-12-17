import pytest
from django.urls import reverse

from items.models import Item
from ledger.models import LedgerEntry, LootParcel, LootParcelLine
from ledger.services import coin_balance
from play_sessions.models import PlaySession, SessionAttendance
from player_characters.tests.characters.conftest import _character
from player_characters.tests.characters.test_adjust import url
from player_characters.tests.characters.test_bulk_award import (
    bulk_award_url,
    bulk_payload,
    coin_fields,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U579")]


@pytest.fixture
def second_character(club, player):
    return _character(club, player, "Brannoc")


def make_parcel(club, user, items, coins=250, name="Cave Loot"):
    parcel = LootParcel.objects.create(club=club, name=name, coins=coins, created_by=user)
    for item, qty in items:
        LootParcelLine.objects.create(parcel=parcel, item=item, quantity=qty)
    return parcel


@pytest.fixture
def parcel(club, game_master, item):
    other = Item.objects.create(club=club, name="Potion", value_cp=50)
    return make_parcel(club, game_master, [(item, 2), (other, 1)])


def many_items(club, n):
    return [(Item.objects.create(club=club, name=f"Gem {i}", value_cp=5), i + 1) for i in range(n)]


def test_adjust_get_fills_coins_and_items(login, game_master, club, character, parcel, item):
    r = login(game_master).get(url(club, character, "adjust") + f"?parcel={parcel.pk}")
    assert r.context["form"].initial["coins"] == 250
    forms = r.context["formset"].forms
    assert [f.initial["quantity"] for f in forms[:2]] == [2, 1]
    assert forms[0].initial["item"] == item.pk
    html = r.content.decode()
    assert "Rope" in html and "Potion" in html


def test_adjust_five_line_parcel_saves(login, game_master, club, character):
    lines = many_items(club, 5)
    parcel = make_parcel(club, game_master, lines, coins=300)
    c = login(game_master)
    page = c.get(url(club, character, "adjust") + f"?parcel={parcel.pk}")
    assert page.context["formset"].total_form_count() == 5
    data = {
        "note": "loot",
        "date": "2025-01-02",
        "direction": "give",
        "coins_cp": "300",
        "once_token": "t5",
        "items-TOTAL_FORMS": "5",
        "items-INITIAL_FORMS": "0",
        "items-MIN_NUM_FORMS": "0",
        "items-MAX_NUM_FORMS": "5",
    }
    for i, (item, qty) in enumerate(lines):
        data[f"items-{i}-item"] = item.pk
        data[f"items-{i}-quantity"] = qty
    assert c.post(url(club, character, "adjust"), data).status_code == 302
    entry = LedgerEntry.objects.get(character=character)
    assert entry.lines.count() == 6
    assert coin_balance(character) == 300


def test_bulk_get_fills_every_character(
    login, game_master, club, character, second_character, parcel
):
    r = login(game_master).get(bulk_award_url(club) + f"?parcel={parcel.pk}")
    assert r.status_code == 200
    data = r.context["character_data"]
    assert len(data) >= 2
    for cd in data:
        assert cd["coins_form"].initial["coins"] == 250
        rows = cd["item_rows"]
        assert len(rows) == 3
        assert rows[0]["quantity"] == "2" and rows[1]["quantity"] == "1"
        assert rows[0]["item_id"] and rows[1]["item_id"] and not rows[2]["item_id"]


def test_bulk_with_session_and_parcel(login, game_master, club, character, parcel):
    session = PlaySession.objects.create(
        club=club, title="Wrap night", starts_at="2025-01-10T18:00:00Z"
    )
    SessionAttendance.objects.create(session=session, character=character, played=True)
    r = login(game_master).get(bulk_award_url(club) + f"?session={session.pk}&parcel={parcel.pk}")
    assert "Wrap night" in r.content.decode()
    cd = next(d for d in r.context["character_data"] if d["character"] == character)
    assert cd["checked"]
    assert cd["coins_form"].initial["coins"] == 250
    assert cd["item_rows"][0]["quantity"] == "2"


@pytest.mark.parametrize("page", ["adjust", "bulk"])
def test_other_club_parcel_is_404(login, game_master, club, other_club, character, page, item):
    foreign = make_parcel(other_club, game_master, [], coins=5, name="Foreign")
    path = bulk_award_url(club) if page == "bulk" else url(club, character, "adjust")
    c = login(game_master)
    assert c.get(path + f"?parcel={foreign.pk}").status_code == 404
    assert c.get(path + "?parcel=abc").status_code == 200


def test_post_ignores_parcel(login, game_master, club, character, parcel):
    c = login(game_master)
    data = bulk_payload([character], {}, coins={character: 500})
    data["once_token"] = "tok-parcel"
    data["parcel"] = str(parcel.pk)
    path = bulk_award_url(club) + f"?parcel={parcel.pk}"
    assert c.post(path, data).status_code == 302
    assert c.post(path, data).status_code == 302
    assert coin_balance(character) == 500
    assert LedgerEntry.objects.filter(character=character).count() == 1
    assert coin_fields(character.pk, 500)


def test_adjust_post_with_unknown_parcel_is_not_404(login, game_master, club, character):
    data = {
        "note": "x",
        "date": "2025-01-02",
        "direction": "give",
        "coins_cp": "10",
        "parcel": "99999",
        "items-TOTAL_FORMS": "3",
        "items-INITIAL_FORMS": "0",
    }
    r = login(game_master).post(url(club, character, "adjust") + "?parcel=99999", data)
    assert r.status_code == 302
    assert coin_balance(character) == 10


@pytest.mark.parametrize("page", ["adjust", "bulk"])
def test_picker_shown_only_with_parcels(login, game_master, club, character, page):
    path = bulk_award_url(club) if page == "bulk" else url(club, character, "adjust")
    c = login(game_master)
    html = c.get(path).content.decode()
    assert "parcel-picker" not in html
    assert "Make a loot parcel" in html
    assert reverse("ledger:parcels", args=[club.slug]) in html
    make_parcel(club, game_master, [], coins=5)
    html = c.get(path).content.decode()
    assert 'id="parcel-picker"' in html
    assert "Make a loot parcel" not in html


def test_retired_item_not_filled(login, game_master, club, character, item):
    gone = Item.objects.create(club=club, name="Old Idol", value_cp=1)
    parcel = make_parcel(club, game_master, [(item, 1), (gone, 1)])
    Item.objects.filter(pk=gone.pk).update(retired=True)
    r = login(game_master).get(url(club, character, "adjust") + f"?parcel={parcel.pk}")
    html = r.content.decode()
    assert "Old Idol" not in html
    assert "Rope" in html
