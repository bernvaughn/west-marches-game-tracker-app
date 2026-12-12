"""Tests for the eight starting equipment stub change kinds.

The stubs register, refuse "not built yet", and still render the shared
review template through ``preview_for`` so the review page shows the notices.
"""

import pytest
from django.urls import reverse

from agent_access.change_kinds import get
from agent_access.change_kinds.base import ChangeInvalid
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from starting_equipment.models import StartingEquipmentTemplate

STARTING_KINDS = [
    "starting_class_entry",
    "starting_class_entry_remove",
    "starting_background_entry",
    "starting_background_entry_remove",
    "starting_level_grant",
    "starting_level_remove",
    "starting_magic_entitlement",
    "starting_magic_remove",
]

STARTING_LABELS = {
    "starting_class_entry": "Starting class entry",
    "starting_class_entry_remove": "Remove starting class entry",
    "starting_background_entry": "Starting background entry",
    "starting_background_entry_remove": "Remove starting background entry",
    "starting_level_grant": "Starting level grant",
    "starting_level_remove": "Remove starting level grant",
    "starting_magic_entitlement": "Starting magic entitlement",
    "starting_magic_remove": "Remove starting magic entitlement",
}

STARTING_TEMPLATE = "agent_access/changes/preview/starting_equipment.html"

# C5 (level grant/remove) and C6 (magic entitlement) are built, so only the
# other four kinds still refuse.
STUB_KINDS = [
    key
    for key in STARTING_KINDS
    if key
    not in {
        "starting_level_grant",
        "starting_level_remove",
        "starting_magic_entitlement",
        "starting_magic_remove",
    }
]


@pytest.mark.django_db
def test_all_eight_stub_kinds_registered(club):
    for key in STARTING_KINDS:
        kind = get(key)
        assert kind.key == key
        assert kind.label == STARTING_LABELS[key]


@pytest.mark.django_db
@pytest.mark.parametrize("key", STUB_KINDS)
def test_stub_refuses_not_built_yet(club, key):
    kind = get(key)
    if kind.validate.__name__ != "_not_built_yet":
        pytest.skip("built")
    with pytest.raises(ChangeInvalid, match="not built yet"):
        kind.validate(club, {})
    with pytest.raises(ChangeInvalid, match="not built yet"):
        kind.snapshot(club, {})
    with pytest.raises(ChangeInvalid, match="not built yet"):
        kind.apply(None, None)
    with pytest.raises(ChangeInvalid, match="not built yet"):
        kind.undo(None, None)
    assert kind.diff(None) == []


@pytest.mark.django_db
@pytest.mark.parametrize("key", STARTING_KINDS)
def test_preview_for_returns_starting_template(club, key):
    """preview_for dispatches every starting kind to the shared template."""
    change = ProposedChange(
        club=club,
        kind=key,
        payload={
            "template_id": 999,
            "template_name": "Test Template",
            "active_template_id": 1,
        },
    )
    result = preview_for(change)
    assert result is not None, f"preview_for returned None for {key}"
    template_name, ctx = result
    assert template_name == STARTING_TEMPLATE
    assert "before_blocks" in ctx
    assert "after_blocks" in ctx
    assert "not_active" in ctx
    assert "active_changed" in ctx


@pytest.mark.django_db
def test_change_detail_view_shows_all_three_notices(club, club_admin, login, gm_connection):
    """The real change detail page renders the shared template's notices."""
    active_tpl = StartingEquipmentTemplate.objects.create(
        club=club, name="Current Active", is_active=True
    )
    other_tpl = StartingEquipmentTemplate.objects.create(
        club=club, name="Old Template", is_active=False
    )
    conn, _secret = gm_connection
    change = ProposedChange.objects.create(
        club=club,
        connection=conn,
        kind="starting_class_entry",
        payload={
            # Proposal targets a template that is not the active one, and the
            # active template has changed since the proposal was made.
            "template_id": other_tpl.pk,
            "template_name": other_tpl.name,
            "active_template_id": other_tpl.pk,
        },
        status="pending",
    )
    assert active_tpl.pk != other_tpl.pk

    client = login(club_admin)
    url = reverse("agent_access:change_detail", args=[club.slug, change.pk])
    response = client.get(url)
    assert response.status_code == 200
    html = response.content.decode()
    assert "This is not the active template" in html
    assert "The active template changed after this proposal was made" in html
    assert "future claims only" in html


@pytest.mark.django_db
def test_router_refuses_unknown_table(mcp, gm_connection):
    _conn, secret = gm_connection
    status, result = mcp(secret, "propose_starting_level_remove", table="bogus")
    assert status == 200
    assert result.get("isError") is True
    text = result["content"][0]["text"]
    assert 'table must be "coins" or "magic"' in text


@pytest.mark.django_db
def test_router_routes_to_the_built_coins_kind(mcp, gm_connection):
    """The coins remove kind is built: the router reaches its validation."""
    _conn, secret = gm_connection
    status, result = mcp(
        secret, "propose_starting_level_remove", table="coins", min_level=2, max_level=4
    )
    assert status == 200
    assert result.get("isError") is True
    text = result["content"][0]["text"]
    assert "not built yet" not in text
