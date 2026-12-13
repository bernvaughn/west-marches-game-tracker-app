"""Tests for item and tag gate references in usage reports and retire/delete guards."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import Membership, User
from downtime.adventure.gates import gate_state
from downtime.tests.factories import make_adventure
from items.models import Item, ItemTag
from items.services import GatedReferenceError, delete_or_retire
from items.services_rename.merge_items import _merge_items
from items.where_used import item_usage, tag_usage, usage_warnings
from ledger.services import Line, record
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("D13"), pytest.mark.story("D16")]


def make_action(club, name="Explore the old watchtower"):
    from downtime.models import DowntimeAction

    return DowntimeAction.objects.create(
        club=club, name=name, cost=1, description="A demo adventure."
    )


def make_tag(club, name="metal"):
    return ItemTag.objects.get_or_create(club=club, name=name)[0]


def admin_client(club):
    client = Client()
    admin = User.objects.create_superuser("admin@example.com", password="pw")
    Membership.objects.create(user=admin, club=club, is_club_admin=True)
    client.force_login(admin)
    return client


# ---- item_usage adventure gates ----


def test_item_usage_lists_item_gate(club, item):
    """An item used as a gate shows in item_usage adventure_gates."""
    action = make_action(club)
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    root = make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"item_id": rope.pk},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )
    choice = root.choices.get()

    report = item_usage(club, rope, can_see_gm=True)

    assert report["adventure_gates_total"] == 1
    assert len(report["adventure_gates"]) == 1
    row = report["adventure_gates"][0]
    assert row["action_id"] == action.pk
    assert row["action_name"] == action.name
    assert row["choice_id"] == choice.pk
    assert row["choice_label"] == "Gated choice"
    assert row["gate_item_id"] == rope.pk
    assert row["gate_item_name"] == rope.name


def test_item_usage_other_club_no_gates(club, other_club, item):
    """Gate references from another club are not listed."""
    rope = Item.objects.create(club=other_club, name="Rope", value_cp=100)
    action = make_action(other_club)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {"label": "Gated", "gate": {"item_id": rope.pk}, "goes_to": {"outcome": {}}}
            ],
        },
    )

    report = item_usage(club, rope, can_see_gm=True)
    assert report["adventure_gates_total"] == 0


def test_item_usage_no_gates_for_unused_item(club, item):
    """An item that is not a gate returns zero adventure_gates."""
    report = item_usage(club, item, can_see_gm=True)
    assert report["adventure_gates_total"] == 0
    assert report["adventure_gates"] == []


# ---- tag_usage ----


def test_tag_usage_lists_tag_gate(club, item):
    """A tag used as a gate shows in tag_usage."""
    action = make_action(club)
    tag = make_tag(club, "metal")
    root = make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"tag": tag},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )
    choice = root.choices.get()

    usage = tag_usage(club, tag, can_see_gm=True)

    assert usage["total"] == 1
    assert len(usage["rows"]) == 1
    row = usage["rows"][0]
    assert row["action_id"] == action.pk
    assert row["action_name"] == action.name
    assert row["choice_id"] == choice.pk
    assert row["choice_label"] == "Gated choice"
    assert row["gate_tag_id"] == tag.pk
    assert row["gate_tag_name"] == tag.name


def test_tag_usage_other_club_empty(club, other_club):
    """Tag gates from another club are not listed."""
    tag = ItemTag.objects.create(club=other_club, name="metal")
    action = make_action(other_club)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [{"label": "Gated", "gate": {"tag": tag}, "goes_to": {"outcome": {}}}],
        },
    )

    usage = tag_usage(club, tag, can_see_gm=True)
    assert usage["total"] == 0


# ---- secret outcome filtering ----


def test_item_usage_hides_secret_outcome_from_non_gm(club, item):
    """A secret (shown=False) outcome reward is hidden from non-GM usage rows."""
    from downtime.models import DowntimeEntry

    action = make_action(club)
    root = make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated",
                    "gate": {"item_id": item.pk},
                    "goes_to": {
                        "outcome": {
                            "entries": [
                                {
                                    "label": "Secret prize",
                                    "shown": False,
                                    "items": [{"item": item, "quantity": 1}],
                                }
                            ]
                        }
                    },
                }
            ],
        },
    )
    choice = root.choices.get()
    entry = DowntimeEntry.objects.filter(outcome__isnull=False).get()

    # Non-GM: secret entry excluded from rows and total
    report_non_gm = item_usage(club, item, can_see_gm=False)
    assert report_non_gm["downtime_rewards_total"] == 0
    assert report_non_gm["downtime_rewards"] == []
    # But the gate reference is still listed
    assert report_non_gm["adventure_gates_total"] == 1
    assert report_non_gm["adventure_gates"][0]["choice_id"] == choice.pk

    # GM: secret entry visible
    report_gm = item_usage(club, item, can_see_gm=True)
    assert report_gm["downtime_rewards_total"] == 1
    assert report_gm["downtime_rewards"][0]["entry_id"] == entry.pk


def test_item_usage_secret_outcome_excluded_from_total_references_non_gm(club, item):
    """The secret entry does not count toward total_references for non-GM."""
    action = make_action(club)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated",
                    "gate": {"item_id": item.pk},
                    "goes_to": {
                        "outcome": {
                            "entries": [
                                {
                                    "label": "Secret prize",
                                    "shown": False,
                                    "items": [{"item": item, "quantity": 1}],
                                }
                            ]
                        }
                    },
                }
            ],
        },
    )

    report_non_gm = item_usage(club, item, can_see_gm=False)
    # Only the gate reference counts
    assert report_non_gm["total_references"] == 1

    report_gm = item_usage(club, item, can_see_gm=True)
    # Gate + secret downtime reward
    assert report_gm["total_references"] == 2


# ---- retire/delete guards ----


def test_delete_gated_item_is_blocked(club, item):
    """Deleting a gated item is blocked; it is neither retired nor deleted."""
    action = make_action(club)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"item_id": item.pk},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )

    client = admin_client(club)
    url = reverse("items:delete", args=[club.slug, item.pk])
    resp = client.post(url, follow=True)
    item.refresh_from_db()
    assert not item.retired
    assert Item.objects.filter(pk=item.pk).exists()
    assert "gates the adventure choice" in resp.content.decode()


def test_retire_gated_item_is_blocked(club, item):
    """Retiring a gated item is blocked with a clear message."""
    action = make_action(club)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"item_id": item.pk},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )

    client = admin_client(club)
    url = reverse("items:retire", args=[club.slug, item.pk])
    resp = client.post(url, follow=True)
    item.refresh_from_db()
    assert not item.retired
    assert "gates the adventure choice" in resp.content.decode()


def test_delete_or_retire_raises_on_gated_item(club, item):
    """delete_or_retire raises GatedReferenceError for a gated item."""
    action = make_action(club)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"item_id": item.pk},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )

    with pytest.raises(GatedReferenceError):
        delete_or_retire(item)


def test_delete_ungated_item_still_works(club, item):
    """An ungated, unused item is still deleted normally."""
    client = admin_client(club)
    url = reverse("items:delete", args=[club.slug, item.pk])
    client.post(url, follow=True)
    assert not Item.objects.filter(pk=item.pk).exists()


# ---- usage_warnings include adventure gates ----


def test_usage_warnings_include_adventure_gate(club, item):
    """usage_warnings mentions adventure gates for a gated item."""
    action = make_action(club)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"item_id": item.pk},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )

    result = usage_warnings(club, "item_retire", {"name": item.name}, can_see_gm=True)
    assert len(result) == 1
    assert "adventure gate" in result[0]


# ---- retired tag still satisfies gate ----


def test_retired_tag_gate_still_matches_held_item(club, item, player):
    """A retired tag still satisfies its gate through a held item."""
    action = make_action(club)
    tag = ItemTag.objects.create(club=club, name="metal", retired=True)
    root = make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"tag": tag},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )
    choice = root.choices.get()

    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Tester")
    record(character, "award", [Line(item=item, quantity=1)])
    item.tags.add(tag)

    state = gate_state(character, choice)
    assert state.state == "open"
    assert state.requirement == f"Needs an item tagged {tag.name}"


def test_tag_list_warns_about_retired_gated_tag(club, item):
    """The tag list warns when a retired tag still gates a choice."""
    action = make_action(club)
    tag = ItemTag.objects.create(club=club, name="metal", retired=True)
    make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"tag": tag},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )

    client = admin_client(club)
    url = reverse("items:tags", args=[club.slug])
    resp = client.get(url)
    assert resp.status_code == 200
    assert "metal" in resp.content.decode()
    content = resp.content.decode().lower()
    assert "gate" in content or "adventure" in content


# ---- item merge repoints gate_item ----


def test_item_merge_repoints_gate_item(club, item):
    """Merging a gated item into another repoints gate_item to the target."""
    action = make_action(club)
    target = Item.objects.create(club=club, name="Target Rope", value_cp=100)
    root = make_adventure(
        action,
        {
            "text": "Start",
            "choices": [
                {
                    "label": "Gated choice",
                    "gate": {"item_id": item.pk},
                    "goes_to": {"outcome": {"entries": []}},
                }
            ],
        },
    )
    choice = root.choices.get()

    _merge_items(club, item, target, log=lambda msg: None)

    choice.refresh_from_db()
    assert choice.gate_item_id == target.pk
