"""The character switcher primes the request memo in grouped queries (U978)."""

import io

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from core import request_memo
from downtime import services as downtime
from downtime.models import DowntimePointEntry
from items.models import Item
from ledger import services as ledger
from ledger.services import Line, record
from player_characters import junk
from player_characters.models import Character, JunkMark
from player_characters.selector_context import character_selector_context
from tests.test_query_budgets import measure

pytestmark = [pytest.mark.story("U978"), pytest.mark.django_db]


@pytest.fixture
def memo_on():
    token = request_memo._store.set({})
    yield
    request_memo._store.reset(token)


def _equip(club, owner, name, rope, arrows, *, dead=False):
    char = Character.objects.create(
        club=club, owner=owner, name=name, died_on=timezone.localdate() if dead else None
    )
    record(
        char, "award", [Line(coins=250), Line(item=rope, quantity=2), Line(item=arrows, quantity=7)]
    )
    DowntimePointEntry.objects.create(character=char, delta=4, kind="award")
    JunkMark.objects.create(character=char, item=rope, quantity=5)
    JunkMark.objects.create(character=char, item=arrows, quantity=3)
    return char


@pytest.fixture
def world(club, player):
    owner = Membership.objects.get(user=player, club=club)
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    arrows = Item.objects.create(
        club=club, name="Arrows", value_cp=5, is_stacked=True, unit_name="arrow"
    )
    unowned = Item.objects.create(club=club, name="Ghost", value_cp=9)
    marked = _equip(club, owner, "Marked", rope, arrows)
    JunkMark.objects.create(character=marked, item=unowned, quantity=1)
    plain = Character.objects.create(club=club, owner=owner, name="Plain")
    dead = _equip(club, owner, "Dead", rope, arrows, dead=True)
    return [marked, plain, dead], owner, rope, arrows


def _primes():
    return [ledger.prime_coin_balances, downtime.prime_balances, junk.prime_junk_rows]


def test_primes_do_nothing_with_memo_off(world, django_assert_num_queries):
    chars = world[0]
    with django_assert_num_queries(0):
        for prime in _primes():
            prime(chars)


def test_primes_keep_a_held_key(world, memo_on):
    chars = world[0]
    pk = chars[0].pk
    for key in (("coin_balance", pk), ("balance", pk), ("junk_rows", pk)):
        request_memo.memo(key, lambda: "held")
    for prime in _primes():
        prime(chars)
    assert request_memo.memo(("coin_balance", pk), lambda: 1) == "held"
    assert request_memo.memo(("balance", pk), lambda: 1) == "held"
    assert request_memo.memo(("junk_rows", pk), lambda: 1) == "held"


def test_primed_values_equal_unprimed(world, memo_on):
    chars = world[0]
    expected = {
        c.pk: (
            ledger._service.coin_balance(c),
            downtime._balance(c),
            junk._junk_rows(c),
        )
        for c in chars
    }
    for prime in _primes():
        prime(chars)
    for c in chars:
        assert ledger.coin_balance(c) == expected[c.pk][0]
        assert downtime.balance(c) == expected[c.pk][1]
        assert junk.junk_rows(c) == expected[c.pk][2]
    assert ledger.coin_balance(chars[1]) == 0
    assert junk.junk_rows(chars[1]) == ()
    assert [r.quantity for r in junk.junk_rows(chars[0])] == [7 - 4, 2]


def test_selector_context_matches_with_memo_on_and_off(world):
    chars = world[0]
    off = [character_selector_context(c) for c in chars]
    token = request_memo._store.set({})
    try:
        for prime in _primes():
            prime(chars)
        on = [character_selector_context(c) for c in chars]
    finally:
        request_memo._store.reset(token)
    assert on == off


def _owner_with(club, user, count):
    owner = Membership.objects.get(user=user, club=club)
    rope, _ = Item.objects.get_or_create(club=club, name="Rope", defaults={"value_cp": 100})
    arrows, _ = Item.objects.get_or_create(
        club=club, name="Arrows", defaults={"value_cp": 5, "is_stacked": True, "unit_name": "arrow"}
    )
    start = Character.objects.filter(owner=owner).count()
    for i in range(start, start + count):
        _equip(club, owner, f"Hero {i}", rope, arrows)


def _map_count(club, user, login):
    return measure(login(user), reverse("map:index", args=[club.slug]))[0]


def test_map_costs_the_same_with_two_and_six_characters(club, player, login):
    _owner_with(club, player, 2)
    two = _map_count(club, player, login)
    _owner_with(club, player, 4)
    assert Character.objects.filter(owner__user=player).count() == 6
    assert _map_count(club, player, login) == two


def test_map_stays_within_15_queries_with_six_characters():
    call_command("seed_demo", stdout=io.StringIO())
    club = Club.objects.get()
    alice = User.objects.get(email="alice@example.com")
    owner = Membership.objects.get(user=alice, club=club)
    for i in range(6 - Character.objects.filter(owner=owner).count()):
        Character.objects.create(club=club, owner=owner, name=f"Extra {i}")
    from django.test import Client

    client = Client()
    client.force_login(alice)
    count, _ = measure(client, reverse("map:index", args=[club.slug]))
    assert count <= 15
