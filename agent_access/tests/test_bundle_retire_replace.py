"""Bundles: item_retires with replace_with, including a replacement made in the bundle (A99)."""

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from agent_access.change_kinds.bundle import flat_to_children
from agent_access.models import ProposedChange
from items.models import Item
from items.tests.factories import make_enchantment
from ledger.services import Line, item_quantities, record

pytestmark = [pytest.mark.django_db, pytest.mark.story("A99")]


@pytest.fixture
def call_view(client):
    def _call(user, view_name, club_slug, pk):
        client.force_login(user)
        return client.post(
            reverse(f"agent_access:{view_name}", kwargs={"club_slug": club_slug, "pk": pk}),
            {"revision": ProposedChange.objects.get(pk=pk).revision},
        )

    return _call


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=10)


def _bundle(call, conn, **flat):
    err, res = call(conn[1], "propose_bundle", name="Swap", **flat)
    return err, res


def _change(res):
    return ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])


def test_retire_with_ref_is_listed_after_the_new_item():
    children = flat_to_children(
        {
            "item_retires": [{"name": "Torch", "replace_with": {"item_ref": "$lamp"}}],
            "items": [{"temp_id": "$lamp", "name": "Lamp"}],
        }
    )
    assert [c["kind"] for c in children] == ["item_create", "item_retire"]


def test_replacement_made_in_the_bundle(
    call, call_view, gm_connection, club, club_admin, torch, character
):
    record(character, "award", [Line(item=torch, quantity=2)])
    err, res = _bundle(
        call,
        gm_connection,
        item_retires=[{"name": "Torch", "replace_with": {"item_ref": "$lamp"}}],
        items=[{"temp_id": "$lamp", "name": "Lamp", "value_cp": 100}],
    )
    assert not err, res
    change = _change(res)
    retire = change.children.get(kind="item_retire")
    assert retire.payload["replace_with"] == {"item_ref": "$lamp"}
    assert call_view(club_admin, "bundle_approve", club.slug, change.pk).status_code == 302
    lamp = Item.objects.get(club=club, name="Lamp")
    torch.refresh_from_db()
    assert torch.retired is True
    assert item_quantities(character) == {lamp.pk: 2}
    retire.refresh_from_db()
    assert retire.applied["replacement_id"] == lamp.pk


def test_replacement_is_an_enchanted_item_child(call, gm_connection, club, torch):
    base = Item.objects.create(club=club, name="Dagger", value_cp=200)
    ench = make_enchantment(club, flat_cp=1000)
    err, res = _bundle(
        call,
        gm_connection,
        item_retires=[{"name": "Torch", "replace_with": {"item_ref": "$dag"}}],
        enchanted_items=[{"temp_id": "$dag", "base_item_id": base.pk, "enchantment_id": ench.pk}],
    )
    assert not err, res
    kinds = [c.kind for c in _change(res).children.order_by("id")]
    assert kinds == ["enchanted_item_create", "item_retire"]


def test_replacement_is_a_new_enchantment(call, gm_connection, club, torch):
    base = Item.objects.create(club=club, name="Dagger", value_cp=200)
    err, res = _bundle(
        call,
        gm_connection,
        item_retires=[
            {
                "name": "Torch",
                "replace_with": {"base_item_id": base.pk, "enchantment_ref": "$plus"},
            }
        ],
        enchantments=[{"temp_id": "$plus", "name_pattern": "{base} +1", "flat_cp": 1000}],
    )
    assert not err, res
    kinds = [c.kind for c in _change(res).children.order_by("id")]
    assert kinds == ["enchantment_create", "item_retire"]


def test_native_children_order_puts_retire_last_in_approval(
    call, call_view, gm_connection, club, club_admin, torch
):
    from agent_access.change_kinds.bundle import ordered_children

    err, res = _bundle(
        call,
        gm_connection,
        item_retires=[{"name": "Torch", "replace_with": {"item_ref": "$lamp"}}],
        items=[{"temp_id": "$lamp", "name": "Lamp", "value_cp": 1}],
    )
    assert not err, res
    assert [c.kind for c in ordered_children(_change(res))][-1] == "item_retire"


def test_cycle_is_refused_with_a_clear_sentence(call, gm_connection, torch):
    err, res = _bundle(
        call,
        gm_connection,
        item_retires=[{"name": "Torch", "replace_with": {"item_ref": "$new"}}],
        items=[{"temp_id": "$new", "name": "torch", "value_cp": 1}],
    )
    assert err
    assert "Give the new item another name" in str(res)


def test_both_id_and_ref_refused(call, gm_connection, torch):
    other = Item.objects.create(club=torch.club, name="Other", value_cp=1)
    err, res = _bundle(
        call,
        gm_connection,
        item_retires=[
            {"name": "Torch", "replace_with": {"item_id": other.pk, "item_ref": "$lamp"}}
        ],
        items=[{"temp_id": "$lamp", "name": "Lamp", "value_cp": 1}],
    )
    assert err
    assert "both item_id and item_ref" in str(res)


def test_bundle_undo_refused_when_replacement_made_in_bundle(
    call, call_view, gm_connection, club, club_admin, torch, character
):
    record(character, "award", [Line(item=torch, quantity=1)])
    err, res = _bundle(
        call,
        gm_connection,
        item_retires=[{"name": "Torch", "replace_with": {"item_ref": "$lamp"}}],
        items=[{"temp_id": "$lamp", "name": "Lamp", "value_cp": 100}],
    )
    change = _change(res)
    call_view(club_admin, "bundle_approve", club.slug, change.pk)
    resp = call_view(club_admin, "bundle_undo", club.slug, change.pk)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    texts = [str(m) for m in get_messages(resp.wsgi_request)]
    assert any("made in this bundle" in t for t in texts), texts
    torch.refresh_from_db()
    assert torch.retired is True
