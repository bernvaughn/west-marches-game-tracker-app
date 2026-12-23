from collections import Counter
from datetime import date

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse
from django.utils.html import strip_tags

from accounts.models import Membership, SiteSettings
from core import request_memo as rm
from downtime import services as downtime_services
from downtime.models import DowntimePointEntry
from items.models import Item
from ledger.services import Line, coin_balance, record
from map import services as map_services
from player_characters import junk as junk_module
from player_characters.junk import get_junk_summary, junk_rows, set_junk
from player_characters.models import Character
from shops.models import Rotation, Shop

pytestmark = [pytest.mark.django_db, pytest.mark.story("U562")]


@pytest.fixture
def town_setup(club, player, character, item):
    # SiteSettings.load() creates its row on first use, and that write clears the memo.
    SiteSettings.load()
    torch = Item.objects.create(club=club, name="Torch", value_cp=50)
    record(character, "award", [Line(coins=500), Line(item=item, quantity=2)])
    record(character, "award", [Line(item=torch, quantity=1)])
    set_junk(character, item, 1, player)
    set_junk(character, torch, 1, player)
    DowntimePointEntry.objects.create(character=character, delta=3)
    rotation = Rotation.objects.create(club=club, name="Always", open_date=date(2000, 1, 1))
    shop = Shop.objects.create(club=club, name="Fence", buy_percent=50)
    rotation.shops.add(shop)
    return shop, torch


def spy(monkeypatch, obj, name, calls):
    real = getattr(obj, name)

    def wrapper(character, *args, **kwargs):
        calls[name].append(character.pk)
        return real(character, *args, **kwargs)

    monkeypatch.setattr(obj, name, wrapper)


def town(login, player, club):
    return login(player).get(reverse("accounts:player_dashboard", args=[club.slug]))


def test_town_get_works_out_each_summary_once(
    monkeypatch, login, player, club, character, town_setup
):
    import ledger.services as ledger_services

    calls = {n: [] for n in ("coin_balance", "_junk_rows", "_junk_summary", "_balance")}
    spy(monkeypatch, ledger_services._service, "coin_balance", calls)
    spy(monkeypatch, junk_module, "_junk_rows", calls)
    spy(monkeypatch, junk_module, "_junk_summary", calls)
    spy(monkeypatch, downtime_services, "_balance", calls)
    assert town(login, player, club).status_code == 200
    # The dashboard primes the coin, junk and downtime lookups of all owned characters
    # in grouped queries, so those per-character functions may not run at all.
    for name, pks in calls.items():
        assert Counter(pks)[character.pk] <= 1, name
    assert Counter(calls["_junk_summary"])[character.pk] == 1


def test_map_card_works_out_uncredited_tiles_once(
    monkeypatch, login, player, club, character, town_setup
):
    real = map_services.get_uncredited_tiles
    seen = []

    def fake(c, ch):
        seen.append(ch.pk)
        result = real(c, ch)
        result.total_uncredited = 1
        return result

    monkeypatch.setattr("accounts.dashboard_providers.get_uncredited_tiles", fake)
    assert town(login, player, club).status_code == 200
    assert seen == [character.pk]


def page_text(response):
    return " ".join(strip_tags(response.content.decode()).split())


def test_sale_shows_new_coins_and_junk_on_next_get(login, player, club, character, town_setup):
    shop, torch = town_setup
    client = login(player)
    url = reverse("accounts:player_dashboard", args=[club.slug])
    before = page_text(client.get(url))
    assert "5 gp" in before and "5 gp 2 sp" not in before
    assert "Junk 2" in before
    sell = reverse("shops:sell_junk", args=[club.slug, shop.pk])
    client.post(sell, {"item": [torch.pk], f"qty_{torch.pk}": 1})
    after = page_text(client.get(url))
    assert "5 gp 2 sp 5 cp" in after
    assert "Junk 1" in after and "Junk 2" not in after


def make_other(club, player):
    user = type(player).objects.create_user(email="other@example.com", password="x")
    owner = Membership.objects.create(user=user, club=club)
    return Character.objects.create(club=club, owner=owner, name="Bryn")


def test_two_characters_never_share_a_value(club, player, character, item, town_setup):
    other = make_other(club, player)
    record(other, "award", [Line(coins=7), Line(item=item, quantity=5)])
    set_junk(other, item, 5, other.owner.user)
    DowntimePointEntry.objects.create(character=other, delta=9)
    out = {}

    def view(request):
        for ch in (character, other):
            out[ch.pk] = (
                coin_balance(ch),
                [r.quantity for r in junk_rows(ch)],
                get_junk_summary(ch)["count"],
                downtime_services.balance(ch),
            )
        return HttpResponse()

    rm.RequestMemoMiddleware(view)(RequestFactory().get("/"))
    assert out[character.pk] == (500, [1, 1], 2, 3)
    assert out[other.pk] == (7, [5], 1, 9)


def test_memoised_junk_values_are_read_only(club, player, character, town_setup):
    seen = {}

    def view(request):
        seen["rows"] = junk_rows(character)
        summary = get_junk_summary(character)
        with pytest.raises(TypeError):
            summary["count"] = 99
        seen["ok"] = True
        return HttpResponse()

    rm.RequestMemoMiddleware(view)(RequestFactory().get("/"))
    assert isinstance(seen["rows"], tuple) and seen["ok"]
