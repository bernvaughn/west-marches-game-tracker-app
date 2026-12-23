"""Bundle tests for adventure item references (gate and outcome reward)."""

import copy

import pytest
from django.urls import reverse

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable
from agent_access.change_kinds.bundle import approve_child as bundle_approve_child
from agent_access.change_kinds.bundle import ordered_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import undo
from downtime.models import AdventureChoice, DowntimeAction, DowntimeEntryItem
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("A64")]


@pytest.fixture
def call_view(client):
    def _call(user, view_name, club_slug, pk, data=None, method="post"):
        client.force_login(user)
        url = reverse(f"agent_access:{view_name}", kwargs={"club_slug": club_slug, "pk": pk})
        if method == "post":
            return client.post(
                url,
                {
                    "revision": ProposedChange.objects.get(pk=pk).revision,
                    **(data or {}),
                },
            )
        return client.get(url)

    return _call


def _tree(gate=None, reward=None):
    return {
        "prompts": [
            {
                "key": "p1",
                "text": "A fork.",
                "choices": [
                    {"label": "Walk on", "goes_to": {"outcome": {"entries": [{"label": "Dust"}]}}},
                    {
                        "label": "Use the lantern",
                        "gate": gate if gate is not None else {"item_ref": "$lantern"},
                        "goes_to": {
                            "outcome": {
                                "entries": [
                                    {
                                        "label": "Treasure",
                                        "items": [
                                            reward
                                            if reward is not None
                                            else {"item_ref": "$lantern", "quantity": 1}
                                        ],
                                    }
                                ]
                            }
                        },
                    },
                ],
            }
        ]
    }


def _children(tree=None):
    return [
        {"temp_id": "$lantern", "kind": "item_create", "payload": {"name": "Lantern"}},
        {
            "temp_id": "$hunt",
            "kind": "downtime_action_create",
            "payload": {"name": "Hunt", "adventure": tree or _tree()},
        },
    ]


def _propose(gm_connection, children):
    change, _ = propose_bundle_svc(gm_connection[0], children, name="Adv")
    return change


def _writes(club):
    return (
        Item.objects.for_club(club).count(),
        DowntimeAction.objects.for_club(club).count(),
    )


def test_propose_keeps_refs_and_writes_nothing(gm_connection, club):
    before = _writes(club)
    change = _propose(gm_connection, _children())
    assert _writes(club) == before
    tree = change.children.get(temp_id="$hunt").payload["adventure"]
    choice = tree["prompts"][0]["choices"][1]
    assert choice["gate"] == {"item_ref": "$lantern"}
    reward = choice["goes_to"]["outcome"]["entries"][0]["items"][0]
    assert reward["item_ref"] == "$lantern"
    assert "item_id" not in reward


def test_action_waits_for_item(gm_connection, club, club_admin):
    change = _propose(gm_connection, _children())
    before = _writes(club)
    with pytest.raises(ChangeNotApplicable) as exc:
        bundle_approve_child(change.children.get(temp_id="$hunt"), club_admin)
    assert "Waiting for:" in str(exc.value)
    assert "Lantern" in str(exc.value)
    assert _writes(club) == before


def test_approve_and_undo_bundle(call_view, gm_connection, club, club_admin):
    change = _propose(gm_connection, _children())
    resp = call_view(club_admin, "bundle_approve", club.slug, change.pk)
    assert resp.status_code == 302
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    item = Item.objects.for_club(club).get(name="Lantern")
    gate = AdventureChoice.objects.get(label="Use the lantern")
    assert gate.gate_item_id == item.pk
    assert DowntimeEntryItem.objects.get(entry__label="Treasure").item_id == item.pk

    undo(change, club_admin)
    assert not AdventureChoice.objects.filter(label="Use the lantern").exists()
    assert not DowntimeEntryItem.objects.exists()
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED


def test_ordered_children_item_first(gm_connection):
    reversed_children = list(reversed(_children()))
    change = _propose_unordered(gm_connection, reversed_children)
    assert change is None
    change = _propose(gm_connection, _children())
    assert [c.temp_id for c in ordered_children(change)] == ["$lantern", "$hunt"]


def _propose_unordered(gm_connection, children):
    with pytest.raises(ChangeInvalid):
        propose_bundle_svc(gm_connection[0], children, name="Fwd")


@pytest.mark.parametrize(
    "gate",
    [{"item_ref": "$missing"}, {"item_ref": "$shop"}],
)
def test_bad_gate_refs_refused(gm_connection, club, gate):
    children = _children(_tree(gate=gate))
    children.insert(1, {"temp_id": "$shop", "kind": "shop_create", "payload": {"name": "Shop"}})
    before = _writes(club)
    with pytest.raises(ChangeInvalid) as exc:
        propose_bundle_svc(gm_connection[0], children, name="Bad")
    assert "$hunt" in str(exc.value.errors)
    assert _writes(club) == before


def test_conflicting_ids_refused(gm_connection, club):
    item = Item.objects.for_club(club).first() or Item.objects.create(club=club, name="Rock")
    for tree in (
        _tree(gate={"item_ref": "$lantern", "item_id": item.pk}),
        _tree(reward={"item_ref": "$lantern", "item_id": item.pk, "quantity": 1}),
    ):
        before = _writes(club)
        with pytest.raises(ChangeInvalid) as exc:
            propose_bundle_svc(gm_connection[0], _children(copy.deepcopy(tree)), name="Both")
        assert any("both item_id and item_ref" in m for m in exc.value.errors.values())
        assert _writes(club) == before
