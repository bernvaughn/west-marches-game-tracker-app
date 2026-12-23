import datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from accounts.review_inbox import ALREADY_DECIDED, OPEN_PAGE
from agent_access.models import ProposedBatch, ProposedChange, ProposedItem, ProposedLine
from items.models import Item
from ledger.models import LedgerEntry
from player_characters.models import Character

pytestmark = [pytest.mark.story("U574"), pytest.mark.django_db]


@pytest.fixture
def batch(club, game_master, gm_connection, character):
    b = ProposedBatch.objects.create(
        club=club,
        connection=gm_connection[0],
        user=game_master,
        date=datetime.date(2026, 5, 1),
        idempotency_key="k1",
        source_notes="Session notes",
    )
    ProposedLine.objects.create(batch=b, character=character, coins=250, note="Gold")
    return b


@pytest.fixture
def proposed_item(club, gm_connection):
    return ProposedItem.objects.create(
        club=club, connection=gm_connection[0], name="Moon Gem", value_cp=50, tags=["gem"]
    )


@pytest.fixture
def change(make_change, gm_connection):
    return make_change(connection=gm_connection[0])


def _list(client, club):
    return client.get(reverse("accounts:review_inbox", args=[club.slug]))


def _keys(response):
    return {(i.source, i.item_key) for i, _label in response.context["rows"]}


def _decide(client, club, source, key, action, reason="", revision=None):
    data = {"source": source, "item_key": str(key), "action": action, "reason": reason}
    if revision is not None:
        data["revision"] = str(revision)
    return client.post(reverse("accounts:review_inbox_decide", args=[club.slug]), data)


def _messages(response):
    return [str(m) for m in response.wsgi_request._messages]


def test_gm_sees_batches_only(club, login, game_master, batch, proposed_item, change):
    r = _list(login(game_master), club)
    assert _keys(r) == {("agent_batches", str(batch.pk))}


def test_admin_sees_changes_and_items_not_batches(
    club, club_admin_client, batch, proposed_item, change
):
    r = _list(club_admin_client, club)
    assert _keys(r) == {
        ("proposed_changes", str(change.pk)),
        ("proposed_items", str(proposed_item.pk)),
    }


def test_player_gets_404(club, login, player, batch):
    assert _list(login(player), club).status_code == 404


def test_other_club_batch_never_shows(club, other_club, login, game_master, batch):
    other = Membership.objects.create(
        user=game_master.__class__.objects.create_user("o@example.com", password="pw"),
        club=other_club,
        is_game_master=True,
    ).user
    r = _list(login(other), other_club)
    assert _keys(r) == set()


def test_previews_render(club, login, game_master, club_admin_client, batch, proposed_item, change):
    gm = login(game_master)
    url = reverse("accounts:review_inbox_preview", args=[club.slug, "agent_batches", batch.pk])
    assert "Session notes" in gm.get(url).content.decode()
    url = reverse(
        "accounts:review_inbox_preview", args=[club.slug, "proposed_items", proposed_item.pk]
    )
    assert "Moon Gem" in club_admin_client.get(url).content.decode()
    url = reverse("accounts:review_inbox_preview", args=[club.slug, "proposed_changes", change.pk])
    assert club_admin_client.get(url).status_code == 200
    assert gm.get(url).status_code == 404


def test_batch_approve_writes_entries_once(club, login, game_master, batch):
    gm = login(game_master)
    _decide(gm, club, "agent_batches", batch.pk, "approve")
    batch.refresh_from_db()
    assert batch.status == ProposedBatch.Status.CONFIRMED
    count = LedgerEntry.objects.count()
    assert count >= 1
    r = _decide(gm, club, "agent_batches", batch.pk, "approve")
    assert ALREADY_DECIDED in _messages(r)
    assert LedgerEntry.objects.count() == count


def test_archived_batch_not_quick_approvable(club, login, game_master, batch, character):
    Character.objects.filter(pk=character.pk).update(archived_at=timezone.now())
    gm = login(game_master)
    row = [i for i, _ in _list(gm, club).context["rows"]][0]
    assert row.quick_approve is False
    assert row.quick_reject is True
    r = _decide(gm, club, "agent_batches", batch.pk, "approve")
    assert OPEN_PAGE in _messages(r)
    batch.refresh_from_db()
    assert batch.status == ProposedBatch.Status.PENDING
    _decide(gm, club, "agent_batches", batch.pk, "reject")
    batch.refresh_from_db()
    assert batch.status == ProposedBatch.Status.DISCARDED


def test_change_approve_applies_once(club, club_admin_client, club_admin, change):
    _decide(
        club_admin_client, club, "proposed_changes", change.pk, "approve", revision=change.revision
    )
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert change.approved_by == club_admin
    r = _decide(club_admin_client, club, "proposed_changes", change.pk, "approve")
    assert ALREADY_DECIDED in _messages(r)


def test_change_reject_stores_reason(club, club_admin_client, change):
    _decide(club_admin_client, club, "proposed_changes", change.pk, "reject", "No thanks")
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REJECTED
    assert change.decision_note == "No thanks"
    _decide(club_admin_client, club, "proposed_changes", change.pk, "reject", "Again")
    change.refresh_from_db()
    assert change.decision_note == "No thanks"


def test_item_approve_creates_one_item(club, club_admin_client, proposed_item):
    _decide(club_admin_client, club, "proposed_items", proposed_item.pk, "approve")
    proposed_item.refresh_from_db()
    assert proposed_item.status == ProposedItem.Status.APPROVED
    item = Item.objects.get(club=club, name="Moon Gem")
    assert proposed_item.approved_item == item
    assert [t.name for t in item.tags.all()] == ["gem"]
    _decide(club_admin_client, club, "proposed_items", proposed_item.pk, "approve")
    assert Item.objects.filter(name="Moon Gem").count() == 1


def test_item_name_clash_stays_pending(club, club_admin_client, proposed_item):
    Item.objects.create(club=club, name="moon gem")
    r = _decide(club_admin_client, club, "proposed_items", proposed_item.pk, "approve")
    assert "already exists" in " ".join(_messages(r))
    proposed_item.refresh_from_db()
    assert proposed_item.status == ProposedItem.Status.PENDING
    assert Item.objects.filter(name__iexact="moon gem").count() == 1


def test_item_reject_once(club, club_admin_client, proposed_item):
    _decide(club_admin_client, club, "proposed_items", proposed_item.pk, "reject")
    proposed_item.refresh_from_db()
    assert proposed_item.status == ProposedItem.Status.REJECTED
    r = _decide(club_admin_client, club, "proposed_items", proposed_item.pk, "reject")
    assert ALREADY_DECIDED in _messages(r)


@pytest.mark.parametrize(
    ("kind", "name", "expected"),
    [
        (
            "Starting class entry",
            "Starting class entry: Barbarian levels 1-20",
            "Starting class entry: Barbarian levels 1-20",
        ),
        (
            "Remove starting background entry",
            "Remove background entry: Sage",
            "Remove starting background entry: Sage",
        ),
        (
            "New enchanted item",
            "Enchanted item: Arrows +1",
            "New enchanted item: Arrows +1",
        ),
        ("Bundle", "Bundle: Demo bundle: potion", "Bundle: Demo bundle: potion"),
        ("Bundle", "Demo bundle: potion", "Bundle: Demo bundle: potion"),
        ("Bundle", "", "Bundle"),
    ],
)
def test_change_title_drops_a_repeated_kind(kind, name, expected):
    from agent_access.hooks_inbox import _change_title

    assert _change_title(kind, name) == expected
