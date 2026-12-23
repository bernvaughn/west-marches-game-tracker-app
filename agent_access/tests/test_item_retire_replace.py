"""Agents propose a retire with a replacement (A99): validate, propose, approve, undo."""

import pytest
from django.urls import reverse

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


@pytest.fixture
def lantern(club):
    return Item.objects.create(club=club, name="Lantern", value_cp=500)


def _validate(call, secret, payload):
    err, res = call(secret, "validate", kind="item_retire", payload=payload)
    assert not err, res
    return res["structuredContent"]


def _errors(out):
    return out["errors"]


def test_validate_accepts_name_form_and_stores_item_id(call, gm_connection, torch, lantern):
    out = _validate(call, gm_connection[1], {"name": "Torch", "replace_with": {"name": "lantern"}})
    assert out["valid"] is True
    assert out["cleaned"]["replace_with"] == {"item_id": lantern.pk}


def test_validate_accepts_item_id_form(call, gm_connection, torch, lantern):
    out = _validate(
        call, gm_connection[1], {"name": "Torch", "replace_with": {"item_id": lantern.pk}}
    )
    assert out["valid"] is True


def test_validate_accepts_enchanted_form(call, gm_connection, club, torch):
    base = Item.objects.create(club=club, name="Dagger", value_cp=200)
    ench = make_enchantment(club, flat_cp=1000)
    rw = {"base_item_id": base.pk, "enchantment_id": ench.pk}
    out = _validate(call, gm_connection[1], {"name": "Torch", "replace_with": rw})
    assert out["valid"] is True
    assert out["cleaned"]["replace_with"] == rw


@pytest.mark.parametrize(
    ("replace_with", "text"),
    [
        ({"name": "Nope"}, "No active catalogue item"),
        ({"name": "Torch"}, "item you are retiring"),
        ({"item_ref": "$x"}, "refs work only inside propose_bundle"),
        ({"base_item_ref": "$x", "enchantment_id": 1}, "refs work only inside propose_bundle"),
        ({"name": "Lantern", "item_id": 1}, "exactly one form"),
        ({"colour": "red"}, "Unknown fields in replace_with"),
        ({}, "exactly one form"),
    ],
)
def test_validate_refusals_are_errors_on_replace_with(
    call, gm_connection, torch, lantern, replace_with, text
):
    out = _validate(call, gm_connection[1], {"name": "Torch", "replace_with": replace_with})
    assert out["valid"] is False
    assert text in str(out), out


def test_refuses_retired_replacement(call, gm_connection, torch, lantern):
    lantern.retired = True
    lantern.save()
    out = _validate(
        call, gm_connection[1], {"name": "Torch", "replace_with": {"item_id": lantern.pk}}
    )
    assert out["valid"] is False
    assert "retired" in str(out)


def test_refuses_other_club_replacement(call, gm_connection, other_club, torch):
    foreign = Item.objects.create(club=other_club, name="Foreign", value_cp=1)
    out = _validate(
        call, gm_connection[1], {"name": "Torch", "replace_with": {"item_id": foreign.pk}}
    )
    assert out["valid"] is False
    assert "not found" in str(out)


def test_refuses_enchantment_that_does_not_fit(call, gm_connection, club, torch):
    base = Item.objects.create(club=club, name="Cloak", value_cp=1, rarity="rare")
    ench = make_enchantment(club)
    rw = {"base_item_id": base.pk, "enchantment_id": ench.pk}
    out = _validate(call, gm_connection[1], {"name": "Torch", "replace_with": rw})
    assert out["valid"] is False


def test_propose_stores_replace_with(call, gm_connection, torch, lantern):
    err, res = call(
        gm_connection[1], "propose_item_retire", name="Torch", replace_with={"name": "Lantern"}
    )
    assert not err, res
    change = ProposedChange.objects.get(pk=res["structuredContent"]["proposed_change_id"])
    assert change.payload["replace_with"] == {"item_id": lantern.pk}


def test_propose_refusal_surfaces(call, gm_connection, torch):
    err, res = call(
        gm_connection[1], "propose_item_retire", name="Torch", replace_with={"name": "Nope"}
    )
    assert err
    assert "replace_with" in str(res) or "No active" in str(res)


def _propose_and_approve(call, call_view, conn, club, club_admin, **kw):
    err, res = call(conn[1], "propose_item_retire", name="Torch", **kw)
    assert not err, res
    pk = res["structuredContent"]["proposed_change_id"]
    assert call_view(club_admin, "change_approve", club.slug, pk).status_code == 302
    return ProposedChange.objects.get(pk=pk)


def test_approve_swaps_copies_and_stores_record(
    call, call_view, gm_connection, club, club_admin, torch, lantern, character
):
    record(character, "award", [Line(item=torch, quantity=3)])
    change = _propose_and_approve(
        call, call_view, gm_connection, club, club_admin, replace_with={"name": "Lantern"}
    )
    torch.refresh_from_db()
    assert torch.retired is True
    assert item_quantities(character) == {lantern.pk: 3}
    assert change.applied["replacement_id"] == lantern.pk
    assert change.applied["replacement_name"] == "Lantern"
    assert change.applied["retired"] is True


def test_undo_swaps_back_and_counts_skipped(
    call, call_view, gm_connection, club, club_admin, torch, lantern, character
):
    record(character, "award", [Line(item=torch, quantity=3)])
    change = _propose_and_approve(
        call, call_view, gm_connection, club, club_admin, replace_with={"name": "Lantern"}
    )
    record(character, "sale", [Line(item=lantern, quantity=-1)])
    assert call_view(club_admin, "change_undo", club.slug, change.pk).status_code == 302
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    torch.refresh_from_db()
    assert torch.retired is False
    assert item_quantities(character) == {torch.pk: 2}
    assert "1" in change.applied["undo_note"]
    assert "skipped" in change.applied["undo_note"]


def test_stale_check_still_applies(
    call, call_view, gm_connection, club, club_admin, torch, lantern
):
    err, res = call(
        gm_connection[1], "propose_item_retire", name="Torch", replace_with={"name": "Lantern"}
    )
    pk = res["structuredContent"]["proposed_change_id"]
    torch.retired = True
    torch.save()
    call_view(club_admin, "change_approve", club.slug, pk)
    assert ProposedChange.objects.get(pk=pk).status == ProposedChange.Status.PENDING


def test_retire_without_replace_with_is_unchanged(
    call, call_view, gm_connection, club, club_admin, torch, lantern, character
):
    record(character, "award", [Line(item=torch, quantity=2)])
    change = _propose_and_approve(call, call_view, gm_connection, club, club_admin)
    assert change.payload == {"name": "Torch"}
    assert change.applied == {"retired": True}
    assert item_quantities(character) == {torch.pk: 2}
    assert call_view(club_admin, "change_undo", club.slug, change.pk).status_code == 302
    torch.refresh_from_db()
    assert torch.retired is False
