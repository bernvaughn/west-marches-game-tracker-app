"""Wrap-up shortcuts: coins for everyone, quantity 1, one row error, odd-amount warning."""

from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from ledger.models import LedgerLine
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    TableUpdate,
)
from play_sessions.wrapup_forms import WrapupForm
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1454")]


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def cast(club, session, player, other_player):
    chars = []
    for user, name in ((player, "Aria"), (other_player, "Bram")):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        char = Character.objects.create(club=club, owner=m, name=name)
        SessionAttendance.objects.create(session=session, character=char, played=True)
        chars.append(char)
    return chars


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


def post_data(chars, **extra):
    data = {"once_token": "tok1", "recap": "We won."}
    for char in chars:
        pk = char.pk
        data[f"c{pk}-played"] = "on"
        data[f"items_{pk}-TOTAL_FORMS"] = "2"
        data[f"items_{pk}-INITIAL_FORMS"] = "0"
        data[f"items_{pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{pk}-MAX_NUM_FORMS"] = "20"
    data.update(extra)
    return data


def coins_of(char):
    lines = LedgerLine.objects.filter(entry__character=char, coins__gt=0)
    return sum(line.coins for line in lines)


def test_coins_for_everyone_and_row_override(login, game_master, url, cast):
    a, b = cast
    data = post_data(cast, coins_all_gp="2", **{f"c{b.pk}-coins_sp": "5"})
    resp = login(game_master).post(url, data)
    assert resp.status_code == 302
    assert coins_of(a) == 200
    assert coins_of(b) == 50


def test_typed_zero_on_a_row_gives_no_coins(login, game_master, url, cast):
    a, b = cast
    data = post_data(cast, coins_all_gp="2", **{f"c{b.pk}-coins_gp": "0"})
    login(game_master).post(url, data)
    assert coins_of(a) == 200
    assert coins_of(b) == 0


def test_give_text_counts_blank_rows_as_loot(club, session, cast):
    form = WrapupForm(post_data(cast, coins_all_gp="2"), session=session, club=club)
    assert "coins or items to 2 characters" in form.give_text()


def test_guest_send_stores_resolved_coins(club, session, cast, game_master, player, login, url):
    guest = get_user_model().objects.create_user("guest@example.com", "pw", display_name="Guest")
    Membership.objects.create(user=guest, club=club)
    table = SessionTable.objects.create(session=session, gm=guest, gm_is_guest=True, name="T")
    SessionAttendance.objects.filter(session=session).update(table=table)
    a, b = cast
    resp = login(guest).post(f"{url}?table={table.pk}", post_data(cast, coins_all_gp="2"))
    assert resp.status_code == 302
    update = TableUpdate.objects.get(table=table)
    got = {line["character_id"]: line["coins_cp"] for line in update.payload["characters"]}
    assert got == {a.pk: 200, b.pk: 200}


def test_blank_item_rows_start_at_one_and_stay_empty(login, game_master, url, cast, session):
    a, _ = cast
    html = login(game_master).get(url).content.decode()
    assert f'name="items_{a.pk}-0-quantity"' in html
    assert 'value="1"' in html.split(f'name="items_{a.pk}-0-quantity"')[1][:200] or (
        'value="1"' in html.split(f'name="items_{a.pk}-0-quantity"')[0][-200:]
    )
    resp = login(game_master).post(url, post_data(cast))
    assert resp.status_code == 302
    assert not LedgerLine.objects.filter(item__isnull=False).exists()


def test_item_without_quantity_shows_the_error_once(login, game_master, url, cast, club):
    a, _ = cast
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    data = post_data(cast, **{f"items_{a.pk}-0-item": str(sword.pk)})
    resp = login(game_master).post(url, data)
    html = resp.content.decode()
    assert resp.status_code == 200
    assert html.count("Pick an item and a quantity, or leave the row blank.") == 1
    assert html.count("Fix the marked rows.") == 1


def amounts_form(club, session, cast, xps, **extra):
    data = post_data(cast, **extra)
    for char, xp in zip(cast, xps, strict=False):
        if xp is not None:
            data[f"c{char.pk}-xp"] = str(xp)
    return WrapupForm(data, session=session, club=club)


@pytest.fixture
def crowd(club, session, cast):
    chars = list(cast)
    member = cast[0].owner
    for name in ("Cy", "Di", "Ed"):
        char = Character.objects.create(club=club, owner=member, name=name, level=10, xp=64000)
        SessionAttendance.objects.create(session=session, character=char, played=True)
        chars.append(char)
    return chars


def test_odd_xp_is_five_times_the_median(club, session, crowd):
    form = amounts_form(club, session, crowd, [500, 100, 100, 100, 100])
    assert form.odd_amounts() == ["Aria gets much more XP than the others."]


def test_equal_or_small_gaps_do_not_warn(club, session, crowd):
    assert amounts_form(club, session, crowd, [100] * 5).odd_amounts() == []
    assert amounts_form(club, session, crowd, [400, 100, 100, 100, 100]).odd_amounts() == []


def test_one_other_amount_is_too_few(club, session, cast):
    assert amounts_form(club, session, cast, [400, 10]).odd_amounts() == []


def test_odd_coins_warn(club, session, crowd):
    extra = {f"c{c.pk}-coins_gp": "1" for c in crowd[1:]}
    extra[f"c{crowd[0].pk}-coins_gp"] = "10"
    form = WrapupForm(post_data(crowd, **extra), session=session, club=club)
    assert form.odd_amounts() == ["Aria gets many more coins than the others."]


def test_two_levels_warns_alone(club, session, cast):
    a, _ = cast
    form = amounts_form(club, session, cast, [900, None])
    assert form.odd_amounts() == ["This XP raises Aria by 2 or more levels."]
    a.refresh_from_db()


def test_high_levels_do_not_fail(club, session, cast):
    for char, level in zip(cast, (19, 20), strict=True):
        char.level, char.xp = level, 300000
        char.save()
    assert amounts_form(club, session, cast, [100, 100]).odd_amounts() == []


def test_odd_amount_saves_and_warns_after(login, game_master, url, cast):
    a, _ = cast
    resp = login(game_master).post(url, post_data(cast, **{f"c{a.pk}-xp": "900"}))
    assert resp.status_code == 302
    a.refresh_from_db()
    assert a.xp == 900
    texts = [str(m) for m in get_messages(resp.wsgi_request)]
    assert "This XP raises Aria by 2 or more levels." in texts


def test_page_shows_the_box_after_a_failed_post(login, game_master, url, cast, club):
    a, _ = cast
    sword = Item.objects.create(club=club, name="Sword", value_cp=100)
    data = post_data(cast, **{f"c{a.pk}-xp": "900", f"items_{a.pk}-0-item": str(sword.pk)})
    html = login(game_master).post(url, data).content.decode()
    assert "This XP raises Aria by 2 or more levels." in html
    assert "data-wrapup-odd>" in html


def test_review_page_shows_coins_field_and_warning(login, game_master, club, session, cast, player):
    a, _ = cast
    table = SessionTable.objects.create(session=session, gm=player, gm_is_guest=True, name="T")
    SessionAttendance.objects.filter(session=session).update(table=table)
    payload = {
        "played": [c.pk for c in cast],
        "characters": [{"character_id": a.pk, "xp": 900}],
        "recap": "",
    }
    update = TableUpdate.objects.create(table=table, proposed_by=player, payload=payload)
    page = reverse("play_sessions:table_update", args=[club.slug, session.pk, update.pk])
    html = login(game_master).get(page).content.decode()
    assert "Coins for everyone who played" in html
    assert "This XP raises Aria by 2 or more levels." in html
