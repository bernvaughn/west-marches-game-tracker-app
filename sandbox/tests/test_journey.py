import pytest
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse

from accounts.models import Club, Membership
from downtime.models import DowntimeAction
from downtime.services import balance
from items.models import Item
from ledger.services import Line, available_items, record
from player_characters.models import Character
from quests.models import Quest, QuestCompletion
from sandbox.models import DemoSandbox
from sandbox.purge import _plain, collect_rows
from sandbox.seeding import prepare_spare
from shops.models import ShopStock

pytestmark = [pytest.mark.django_db, pytest.mark.story("U343")]


@override_settings(DEMO_MODE=True)
def test_visitor_journey_from_claim_to_purge():
    assert prepare_spare() is not None
    client = Client(REMOTE_ADDR="203.0.113.7")

    response = client.post(reverse("sandbox:start"))
    sandbox = DemoSandbox.objects.get(claimed_at__isnull=False)
    slug = sandbox.club.slug
    create = reverse("characters:create", args=[slug])
    assert response["Location"] == create

    # One character, with a few downtime points. A second try goes back to it.
    mine = Character.objects.filter(club=sandbox.club, owner__user=sandbox.visitor)
    assert not mine.exists()
    assert client.post(create, {"name": "Pip"}).status_code == 302
    character = mine.get()
    assert balance(character) == 3
    again = client.post(create, {"name": "Second"})
    assert again["Location"] == reverse("characters:detail", args=[slug, character.pk])
    assert mine.count() == 1

    # Shop: buy 4 Torches.
    record(character, "award", [Line(coins=10_000)], actor=sandbox.visitor)
    torch = Item.objects.get(club=sandbox.club, name="Torch")
    stock = ShopStock.objects.filter(shop__club=sandbox.club, item=torch).first()
    buy = reverse("shops:buy", args=[slug, stock.shop_id, stock.pk])
    assert client.post(buy, {"quantity": 4}).status_code == 302
    assert available_items(character).get(torch.pk, 0) >= 4

    # Quest: turn the Torches in.
    quest = Quest.objects.get(club=sandbox.club, name="Torches for the Watch")
    turn_in = reverse("quests:turn_in", args=[slug, quest.pk])
    assert client.post(turn_in).status_code == 302
    assert QuestCompletion.objects.filter(quest=quest, character=character).count() == 1

    # Downtime: spend one point.
    action = DowntimeAction.objects.get(club=sandbox.club, name="Work at a bakery")
    spend = reverse("downtime:spend", args=[slug, action.pk])
    assert client.post(spend).status_code == 302
    assert balance(character) == 2

    # Closed pages.
    assert (
        client.get(reverse("characters:print_items", args=[slug, character.pk])).status_code == 404
    )
    assert client.get("/admin/").status_code == 404

    # End the demo, reap, and check that nothing of the sandbox is left.
    user_ids = set(
        _plain(Membership).filter(club_id=sandbox.club_id).values_list("user_id", flat=True)
    )
    user_ids.add(sandbox.visitor_id)
    rows = collect_rows(Club.objects.get(pk=sandbox.club_id), user_ids)
    assert rows
    client.post(reverse("sandbox:end"))
    call_command("demo_reap")
    for model, pks in rows.items():
        assert not _plain(model).filter(pk__in=pks).exists(), model
    assert not DemoSandbox.objects.filter(pk=sandbox.pk).exists()
    assert not Club.objects.filter(pk=sandbox.club_id).exists()
