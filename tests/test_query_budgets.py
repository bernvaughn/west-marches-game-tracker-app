"""Query budgets per page on demo data with a 1,000 item catalogue.

A page that sends more queries than its ceiling fails with the ten most common
query origins, so the next person sees what grew.
"""

import io
import traceback
from collections import Counter
from pathlib import Path

import pytest
from django.core.management import call_command
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

BUDGETS = {
    "player_sheet": 52,
    # +2: points line; +1: night watch limit; +1: "You ran" table
    # +2: character description dismissal and club bonus settings
    # +1: session guest GM line on the upcoming sessions card
    "player_town": 76,  # +1: subclass picks for the class text
    "player_shops": 37,
    "player_shop": 41,
    "player_quests": 23,
    "player_downtime": 42,  # +1: the "Stand a night watch" weekly limit
    "gm_items": 34,  # +1 each on admin pages: "Characters of people who left" count
    "gm_quest_form": 26,
    "gm_shop": 35,
    "player_rewards": 31,
    "gm_grant": 36,
    "gm_sheet": 65,  # +1: subclass picks; +1: "Characters of people who left" count; +1: seeded spell grants load
    "player_shop_table": 44,
    "player_sheet_inventory": 61,
}

ITEM_TARGET = 1000
REPO = Path(__file__).resolve().parent.parent
THIS_FILE = Path(__file__).resolve()


def _origin():
    for frame in reversed(traceback.extract_stack()):
        path = Path(frame.filename).resolve()
        parts = path.parts
        if ".venv" in parts or "site-packages" in parts or path == THIS_FILE:
            continue
        if REPO in path.parents:
            return f"{path.relative_to(REPO)}:{frame.name}"
    return "unknown"


class _Recorder:
    def __init__(self):
        self.origins = Counter()

    def __call__(self, execute, sql, params, many, context):
        self.origins[_origin()] += 1
        return execute(sql, params, many, context)


def measure(client, url):
    """Return (query count, origin counter) of a warm GET."""
    client.get(url, follow=True)
    recorder = _Recorder()
    with CaptureQueriesContext(connection) as ctx, connection.execute_wrapper(recorder):
        response = client.get(url, follow=True)
    assert response.status_code == 200, url
    return len(ctx), recorder.origins


def check_budget(page, count, ceiling, origins):
    """Return an error text when `count` is over `ceiling`, else None."""
    if count <= ceiling:
        return None
    lines = [f"{page}: {count} queries, ceiling {ceiling}", "Top query origins:"]
    lines += [f"  {n:4d}  {origin}" for origin, n in origins.most_common(10)]
    return "\n".join(lines)


@pytest.mark.story("U562")
@pytest.mark.django_db
def test_pages_stay_within_query_budgets():
    from accounts.models import Club, Message, User
    from items.models import Item
    from player_characters.models import Character
    from rewards.models import RewardRequest
    from shops.models import Shop

    call_command("seed_demo", stdout=io.StringIO())
    club = Club.objects.get()
    have = Item.objects.filter(club=club).count()
    Item.objects.bulk_create(
        [Item(club=club, name=f"Plain item {i}") for i in range(max(0, ITEM_TARGET - have))]
    )
    slug = club.slug
    alice = User.objects.get(email="alice@example.com")
    gm = User.objects.get(email="gm@example.com")
    sheet = Character.objects.filter(club=club, owner__user=alice).first()
    shop = Shop.objects.filter(club=club).order_by("pk").first()
    aria = Character.objects.get(club=club, name="Aria Windrunner")
    open_request = RewardRequest.objects.get(character=aria, message__status=Message.Status.OPEN)

    def u(name, *args):
        return reverse(name, args=[slug, *args])

    pages = [
        ("player_sheet", alice, u("characters:detail", sheet.pk)),
        ("player_town", alice, u("accounts:player_dashboard")),
        ("player_shops", alice, u("shops:index")),
        ("player_shop", alice, u("shops:detail", shop.pk)),
        ("player_quests", alice, u("quests:index")),
        ("player_downtime", alice, u("downtime:play")),
        ("gm_items", gm, u("items:index")),
        ("gm_quest_form", gm, u("quests:create")),
        ("gm_shop", gm, u("shops:detail", shop.pk)),
        ("player_rewards", alice, u("rewards:character_rewards", aria.pk)),
        ("gm_grant", gm, u("rewards:grant", open_request.pk)),
        ("gm_sheet", gm, u("characters:detail", sheet.pk)),
        ("player_shop_table", alice, u("shops:detail", shop.pk) + "?view=table"),
        ("player_sheet_inventory", alice, u("characters:detail", sheet.pk) + "?tab=inventory"),
    ]
    assert {p[0] for p in pages} == set(BUDGETS)
    errors = []
    for page, user, url in pages:
        client = Client()
        client.force_login(user)
        count, origins = measure(client, url)
        error = check_budget(page, count, BUDGETS[page], origins)
        if error:
            errors.append(error)
    if errors:
        pytest.fail("\n\n".join(errors))


@pytest.mark.story("U562")
def test_failure_lists_top_origins(club, player, login):
    url = reverse("quests:index", args=[club.slug])
    count, origins = measure(login(player), url)
    assert check_budget("quests", count, count, origins) is None
    text = check_budget("quests", count, count - 1, origins)
    assert "Top query origins" in text
    assert ".py:" in text


@pytest.mark.story("U562")
def test_item_quantities_memo_clears_on_write(character, item):
    from core import request_memo
    from ledger import services as ledger

    token = request_memo._store.set({})
    try:
        assert ledger.item_quantities(character) == {}
        ledger.record(character, "award", [ledger.Line(item=item, quantity=2)])
        assert ledger.item_quantities(character) == {item.pk: 2}
        ledger.item_quantities(character)[item.pk] = 99
        assert ledger.item_quantities(character) == {item.pk: 2}
    finally:
        request_memo._store.reset(token)
