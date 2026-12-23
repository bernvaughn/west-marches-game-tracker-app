"""Agent proposals respect the plan's limits (S2d)."""

from types import SimpleNamespace
from unittest import mock

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from accounts.plan_limits import Check, LimitReached, can_add
from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable
from agent_access.change_kinds.bundle import propose_bundle
from agent_access.models import ProposedBatch, ProposedChange, ProposedItem, ProposedLine
from agent_access.services.bulk import bulk_approve
from agent_access.services.changes import approve, propose, undo
from agent_access.services.confirm import ConfirmError, confirm_batch
from agent_access.services.plan_room import PlanLimitRefused
from agent_access.tokens import create_token
from config import plans
from items.models import Item
from ledger.models import LedgerEntry
from shops.models import Shop

pytestmark = pytest.mark.django_db

LIMIT = 3


@pytest.fixture
def plus_club(club, monkeypatch):
    """A club on a Plus owner with small limits."""
    monkeypatch.setitem(plans.LIMITS[plans.PLUS], "items", LIMIT)
    monkeypatch.setitem(plans.LIMITS[plans.PLUS], "town", LIMIT)
    club.owner = User.objects.create_user("owner@example.com", password="pw", plan=plans.PLUS)
    club.save()
    return club


@pytest.fixture
def conn(plus_club, game_master):
    return create_token(game_master, plus_club, "Agent")[0]


@pytest.fixture
def secret(plus_club, game_master):
    return create_token(game_master, plus_club, "Agent 2")[1]


@pytest.fixture
def admin_client(plus_club, login):
    user = User.objects.create_user("adm@example.com", password="pw", display_name="Adm")
    Membership.objects.create(user=user, club=plus_club, is_club_admin=True)
    return login(user)


def fill_items(club, count):
    for i in range(count):
        Item.objects.create(club=club, name=f"filler {i}")


def fill_town(club, count):
    for i in range(count):
        Shop.objects.create(club=club, name=f"filler shop {i}")


def propose_one(conn, kind, name):
    raw = {"name": name}
    if kind == "quest_create":
        item = Item.objects.create(club=conn.club, name=f"req {name}")
        raw["requirements"] = [{"item_id": item.pk, "quantity": 1}]
        raw["rewards"] = [{"coins": 100}]
    change, _ = propose(conn, kind, raw)
    return change


@pytest.mark.story("U381")
def test_item_approve_at_limit_allowed(plus_club, conn, game_master):
    fill_items(plus_club, LIMIT - 1)
    change = propose_one(conn, "item_create", "Last one")
    approve(change, game_master)
    assert Item.objects.filter(club=plus_club, name="Last one").exists()


@pytest.mark.story("U381")
@pytest.mark.story("U380")
def test_item_approve_one_over_refused_and_pending(plus_club, conn, admin_client, game_master):
    change = propose_one(conn, "item_create", "Over")
    fill_items(plus_club, LIMIT)
    with pytest.raises(PlanLimitRefused):
        approve(change, game_master)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    assert not Item.objects.filter(name="Over").exists()

    url = reverse("agent_access:change_approve", args=[plus_club.slug, change.pk])
    response = admin_client.post(url, {"revision": change.revision}, follow=True)
    body = response.content.decode()
    assert "reached the Plus plan" in body
    assert "/plans/" in body
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


@pytest.mark.story("U381")
@pytest.mark.parametrize("kind", ["shop_create", "quest_create"])
def test_town_kinds_at_limit_and_over(plus_club, conn, game_master, kind):
    fill_town(plus_club, LIMIT - 1)
    change = propose_one(conn, kind, "Town thing")
    approve(change, game_master)
    second = propose_one(conn, kind, "Another")
    with pytest.raises(PlanLimitRefused):
        approve(second, game_master)
    second.refresh_from_db()
    assert second.status == ProposedChange.Status.PENDING


@pytest.mark.story("U381")
def test_bundle_approve_counts_creates_together(plus_club, conn, game_master):
    bundle, _ = propose_bundle(
        conn,
        [
            {"temp_id": "$a", "kind": "item_create", "payload": {"name": "A"}},
            {"temp_id": "$b", "kind": "item_create", "payload": {"name": "B"}},
        ],
    )
    fill_items(plus_club, LIMIT - 1)
    with pytest.raises(PlanLimitRefused):
        approve(bundle, game_master)
    bundle.refresh_from_db()
    assert bundle.status == ProposedChange.Status.PENDING
    assert not bundle.children.exclude(status=ProposedChange.Status.PENDING).exists()
    assert Item.objects.filter(club=plus_club).count() == LIMIT - 1


@pytest.mark.story("U381")
def test_propose_bundle_that_does_not_fit_is_refused(plus_club, conn):
    fill_items(plus_club, LIMIT - 1)
    with pytest.raises(ChangeInvalid, match="reached"):
        propose_bundle(
            conn,
            [
                {"temp_id": "$a", "kind": "item_create", "payload": {"name": "A"}},
                {"temp_id": "$b", "kind": "item_create", "payload": {"name": "B"}},
            ],
        )


@pytest.mark.story("U381")
def test_bulk_approve_reports_refused(plus_club, conn, game_master):
    fill_items(plus_club, LIMIT - 1)
    first = propose_one(conn, "item_create", "First")
    second = propose_one(conn, "item_create", "Second")
    result = bulk_approve(plus_club, [first.pk, second.pk], game_master)
    assert len(result.approved) == 1
    assert len(result.refused) == 1
    assert "reached the Plus plan" in result.refused[0].reason


@pytest.mark.story("U381")
def test_awards_batch_refused_records_nothing(plus_club, game_master, conn, player):
    from player_characters.models import Character

    member = Membership.objects.get(user=player, club=plus_club)
    character = Character.objects.create(club=plus_club, owner=member, name="Aria")
    item = Item.objects.create(club=plus_club, name="Base")
    batch = ProposedBatch.objects.create(
        club=plus_club, connection=conn, user=game_master, date="2026-05-01", idempotency_key="k"
    )
    ProposedLine.objects.create(batch=batch, character=character, item=item, quantity=1)
    ProposedLine.objects.create(batch=batch, character=character, coins=10)
    with mock.patch("agent_access.services.confirm.get_or_create_generated_item") as helper:
        helper.side_effect = LimitReached(can_add_fail(plus_club))
        # A line with an enchantment calls the helper; give the line one.
        from items.models import Enchantment

        enchantment = Enchantment.objects.create(club=plus_club, name_pattern="Fine {base}")
        batch.lines.filter(item=item).update(enchantment=enchantment)
        with pytest.raises(ConfirmError):
            confirm_batch(club=plus_club, batch_id=batch.pk, actor=game_master)
    batch.refresh_from_db()
    assert batch.status == ProposedBatch.Status.PENDING
    assert not LedgerEntry.objects.filter(agent_batch=batch).exists()


def can_add_fail(club):
    fill_items(club, LIMIT)
    return can_add(club, "items")


@pytest.mark.story("U381")
def test_limit_raised_inside_apply_is_refused(plus_club, conn, game_master):
    change = propose_one(conn, "item_create", "Stand in")
    check = Check(False, "items", LIMIT, LIMIT, plans.PLUS, "The club is full.")

    def full(*args):
        raise LimitReached(check)

    stub = SimpleNamespace(key="enchanted_item_create", apply=full)
    with mock.patch("agent_access.services.changes.get_kind", return_value=stub):
        with pytest.raises(PlanLimitRefused, match="The club is full."):
            approve(change, game_master)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


@pytest.mark.story("U381")
def test_legacy_proposed_item_approve_full_club(plus_club, admin_client):
    fill_items(plus_club, LIMIT)
    proposed = ProposedItem.objects.create(club=plus_club, name="Legacy gem")
    url = reverse("agent_access:proposed_item_approve", args=[plus_club.slug, proposed.pk])
    response = admin_client.post(url, {"name": "Legacy gem", "description": "", "value": ""})
    assert response.status_code in (200, 302)
    proposed.refresh_from_db()
    assert proposed.status == ProposedItem.Status.PENDING
    assert not Item.objects.filter(name="Legacy gem").exists()


@pytest.mark.story("U381")
def test_propose_refused_on_full_club(plus_club, secret, call):
    fill_items(plus_club, LIMIT)
    err, res = call(secret, "propose_item", name="Nope")
    assert err
    assert "reached the Plus plan" in res["content"][0]["text"]
    assert not ProposedChange.objects.exists()


@pytest.mark.story("U381")
def test_propose_accepted_below_limit(plus_club, secret, call):
    fill_items(plus_club, LIMIT - 1)
    err, _ = call(secret, "propose_item", name="Fits")
    assert not err
    assert ProposedChange.objects.count() == 1


@pytest.mark.story("U381")
def test_propose_town_refused_on_full_club(plus_club, secret, call):
    fill_town(plus_club, LIMIT)
    err, res = call(secret, "propose_shop", name="Nope")
    assert err
    assert "reached the Plus plan" in res["content"][0]["text"]


@pytest.mark.story("U380")
def test_over_limit_club_still_edits(plus_club, conn, game_master):
    item = Item.objects.create(club=plus_club, name="Old name")
    fill_items(plus_club, LIMIT + 2)
    change, _ = propose(conn, "item_update", {"name": "Old name", "description": "New text"})
    approve(change, game_master)
    item.refresh_from_db()
    assert item.description == "New text"


@pytest.mark.story("U390")
def test_sandbox_and_ownerless_clubs_have_no_limit(plus_club, conn, game_master):
    from sandbox.models import DemoSandbox

    fill_items(plus_club, LIMIT)
    DemoSandbox.objects.create(club=plus_club, visitor=plus_club.owner, slot=1)
    approve(propose_one(conn, "item_create", "Sandbox item"), game_master)
    assert Item.objects.filter(name="Sandbox item").exists()


@pytest.mark.story("U390")
def test_ownerless_club_has_no_limit(club, game_master, monkeypatch):
    monkeypatch.setitem(plans.LIMITS[plans.PLUS], "items", 1)
    fill_items(club, 3)
    conn, _ = create_token(game_master, club, "Agent")
    approve(propose_one(conn, "item_create", "Free for all"), game_master)
    assert Item.objects.filter(name="Free for all").exists()


@pytest.mark.story("U380")
def test_undo_of_retire_at_full_club_refused(plus_club, conn, game_master):
    Item.objects.create(club=plus_club, name="Gone")
    change, _ = propose(conn, "item_retire", {"name": "Gone"})
    approve(change, game_master)
    fill_items(plus_club, LIMIT)
    with pytest.raises(ChangeNotUndoable):
        undo(change, game_master)
    assert Item.objects.get(name="Gone").retired
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
