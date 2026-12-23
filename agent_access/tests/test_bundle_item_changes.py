"""Tests for item_update and item_retire as bundle children (A66).

A bundle can retire an item and rename another item to the freed name as one
proposal: validation runs the children in order, approval applies them in one
transaction, undo reverses them in reverse order, and approving a dependent
child alone is refused with a message naming the child it waits for.
"""

import pytest
from django.urls import reverse

from agent_access.change_kinds import ChangeInvalid, ChangeNotApplicable, ChangeNotUndoable
from agent_access.change_kinds.bundle import approve_child as bundle_approve_child
from agent_access.change_kinds.bundle import ordered_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.models import ProposedChange
from agent_access.services.changes import approve, undo
from agent_access.services.pending_update import PendingUpdateError, update_pending
from items.models import Item

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def call_view(client):
    """Call a Django view directly for approve/undo."""

    def _call(user, view_name, club_slug, pk, data=None, method="post", child_pk=None):
        client.force_login(user)
        kwargs = {"club_slug": club_slug, "pk": pk}
        if child_pk is not None:
            kwargs["child_pk"] = child_pk
        url = reverse(f"agent_access:{view_name}", kwargs=kwargs)
        if method == "post":
            return client.post(
                url,
                {
                    "revision": ProposedChange.objects.get(pk=child_pk or pk).revision,
                    "bundle_revision": ProposedChange.objects.get(pk=pk).revision,
                    **(data or {}),
                },
            )
        return client.get(url)

    return _call


@pytest.fixture
def rope_setup(club):
    """Two active catalogue items: Rope and Hempen rope (50 ft)."""
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    hempen = Item.objects.create(club=club, name="Hempen rope (50 ft)", value_cp=50)
    return rope, hempen


def _rope_bundle_children():
    """Retire "Rope", then rename "Hempen rope (50 ft)" to "Rope"."""
    return [
        {"temp_id": "$retire_rope", "kind": "item_retire", "payload": {"name": "Rope"}},
        {
            "temp_id": "$rename",
            "kind": "item_update",
            "payload": {"name": "Hempen rope (50 ft)", "new_name": "Rope"},
        },
    ]


def _propose(gm_connection, children, name="Rope swap"):
    conn, _ = gm_connection
    return propose_bundle_svc(conn, children, name=name)


# =============================================================================
# Propose + approve: retire and rename in one step
# =============================================================================


def test_retire_and_rename_validate_and_approve_in_one_step(
    rope_setup, gm_connection, club, club_admin
):
    """Retire "Rope" + rename "Hempen rope (50 ft)" -> "Rope": one proposal, one approval."""
    rope, hempen = rope_setup
    change, created = _propose(gm_connection, _rope_bundle_children())
    assert created is True

    retire_child = change.children.get(temp_id="$retire_rope")
    rename_child = change.children.get(temp_id="$rename")
    assert retire_child.status == ProposedChange.Status.PENDING
    assert rename_child.status == ProposedChange.Status.PENDING
    # The dry run stored real before snapshots mid-sequence.
    assert retire_child.before == {"retired": False}
    assert rename_child.before["item_id"] == hempen.pk
    # Nothing real changed yet.
    rope.refresh_from_db()
    assert rope.retired is False

    change = approve(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    applied = change.applied["children"]
    assert applied["$retire_rope"]["kind"] == "item_retire"
    assert applied["$rename"]["kind"] == "item_update"
    rope.refresh_from_db()
    hempen.refresh_from_db()
    assert rope.retired is True
    assert hempen.retired is False
    assert hempen.name == "Rope"
    # Exactly one active item is named Rope: the renamed one.
    assert list(
        Item.objects.for_club(club)
        .filter(retired=False, name__iexact="Rope")
        .values_list("pk", flat=True)
    ) == [hempen.pk]
    for child in change.children.all():
        assert child.status == ProposedChange.Status.APPROVED
        assert child.target_id == (rope.pk if child.temp_id == "$retire_rope" else hempen.pk)


def test_flat_format_retire_and_rename_via_mcp(call, gm_connection, club, club_admin, rope_setup):
    """The flat MCP format (item_retires/item_updates) proposes the same bundle."""
    rope, hempen = rope_setup
    _, secret = gm_connection
    err, res = call(
        secret,
        "propose_bundle",
        name="Rope swap",
        item_retires=[{"temp_id": "$r", "name": "Rope"}],
        item_updates=[{"temp_id": "$u", "name": "Hempen rope (50 ft)", "new_name": "Rope"}],
    )
    assert not err
    data = res["structuredContent"]
    assert data["created"] is True
    assert [(c["temp_id"], c["kind"]) for c in data["children"]] == [
        ("$r", "item_retire"),
        ("$u", "item_update"),
    ]

    change = ProposedChange.objects.get(pk=data["proposed_change_id"])
    approve(change, club_admin)
    rope.refresh_from_db()
    hempen.refresh_from_db()
    assert rope.retired is True
    assert hempen.name == "Rope"


def test_propose_bundle_lists_new_params_in_describe(describe_via_mcp, gm_connection):
    """propose_bundle's described fields include item_retires and item_updates."""
    _, secret = gm_connection
    err, data = describe_via_mcp(secret, tool="propose_bundle")
    assert not err
    fields = {f["name"] for f in data["tool"]["fields"]}
    assert "item_retires" in fields
    assert "item_updates" in fields
    assert "items" in fields


def test_describe_mcp_bundle_rule(describe_via_mcp, gm_connection):
    """describe_mcp returns a bundle_rule naming the new children and rules."""
    _, secret = gm_connection
    err, data = describe_via_mcp(secret, topic="bundles")
    assert not err
    rule = data["bundle_rule"]
    assert "item_retires" in rule
    assert "item_updates" in rule
    assert "25" in rule
    assert "freed" in rule


# =============================================================================
# Name clash rules
# =============================================================================


def test_rename_alone_still_refused(rope_setup, gm_connection, club):
    """The same name clash without the retire is still refused."""
    rope, _ = rope_setup
    children = [
        {
            "temp_id": "$rename",
            "kind": "item_update",
            "payload": {"name": "Hempen rope (50 ft)", "new_name": "Rope"},
        }
    ]
    with pytest.raises(ChangeInvalid) as exc:
        _propose(gm_connection, children)
    assert "already exists" in str(exc.value)
    rope.refresh_from_db()
    assert rope.retired is False
    assert not change_exists()


def change_exists():
    return ProposedChange.objects.filter(kind="bundle").exists()


def test_retire_listed_after_rename_refused(rope_setup, gm_connection, club):
    """Retire listed after the rename is refused: the dry run hits the clash first."""
    children = [
        {
            "temp_id": "$rename",
            "kind": "item_update",
            "payload": {"name": "Hempen rope (50 ft)", "new_name": "Rope"},
        },
        {"temp_id": "$retire_rope", "kind": "item_retire", "payload": {"name": "Rope"}},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        _propose(gm_connection, children)
    assert "already exists" in str(exc.value)


def test_retire_frees_name_for_new_item(club, gm_connection, club_admin):
    """A retire frees the name for a later item_create in the same bundle."""
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    children = [
        {"temp_id": "$r", "kind": "item_retire", "payload": {"name": "Rope"}},
        {"temp_id": "$c", "kind": "item_create", "payload": {"name": "Rope", "value_cp": 5}},
    ]
    change, _ = _propose(gm_connection, children)
    approve(change, club_admin)
    rope.refresh_from_db()
    assert rope.retired is True
    new = Item.objects.for_club(club).filter(retired=False, name__iexact="Rope").get()
    assert new.pk != rope.pk
    assert new.value_cp == 5


def test_rename_frees_old_name_for_new_item(club, gm_connection, club_admin):
    """A rename frees the old name for a later item_create in the same bundle."""
    rope = Item.objects.create(club=club, name="Rope", value_cp=100)
    children = [
        {
            "temp_id": "$u",
            "kind": "item_update",
            "payload": {"name": "Rope", "new_name": "Rope Deluxe"},
        },
        {"temp_id": "$c", "kind": "item_create", "payload": {"name": "Rope", "value_cp": 5}},
    ]
    change, _ = _propose(gm_connection, children)
    approve(change, club_admin)
    rope.refresh_from_db()
    assert rope.name == "Rope Deluxe"
    assert rope.retired is False
    new = Item.objects.for_club(club).filter(retired=False, name__iexact="Rope").get()
    assert new.pk != rope.pk


# =============================================================================
# Undo
# =============================================================================


def test_undo_restores_both_items(rope_setup, gm_connection, club, club_admin):
    """Undo reverses the rename first, then the retire, restoring both items."""
    rope, hempen = rope_setup
    change, _ = _propose(gm_connection, _rope_bundle_children())
    change = approve(change, club_admin)

    undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.REVERSED
    rope.refresh_from_db()
    hempen.refresh_from_db()
    assert rope.retired is False
    assert hempen.name == "Hempen rope (50 ft)"
    for child in change.children.all():
        assert child.status == ProposedChange.Status.REVERSED


def test_undo_refuses_and_rolls_back_when_item_edited(rope_setup, gm_connection, club, club_admin):
    """A failing child leaves nothing half applied: undo rolls back entirely."""
    rope, hempen = rope_setup
    change, _ = _propose(gm_connection, _rope_bundle_children())
    change = approve(change, club_admin)
    # Edit the renamed item after approval.
    Item.objects.filter(pk=hempen.pk).update(description="edited after approval")

    with pytest.raises(ChangeNotUndoable):
        undo(change, club_admin)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    rope.refresh_from_db()
    hempen.refresh_from_db()
    assert rope.retired is True
    assert hempen.name == "Rope"
    assert hempen.description == "edited after approval"
    for child in change.children.all():
        assert child.status == ProposedChange.Status.APPROVED


def test_stale_child_fails_approve_all_and_applies_nothing(
    rope_setup, gm_connection, club, club_admin
):
    """An item edited after the proposal makes approve-all fail with nothing applied."""
    rope, hempen = rope_setup
    change, _ = _propose(gm_connection, _rope_bundle_children())
    Item.objects.filter(pk=hempen.pk).update(description="edited after proposal")

    with pytest.raises(ChangeInvalid) as exc:
        approve(change, club_admin)
    assert "changed since it was proposed" in str(exc.value)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING
    rope.refresh_from_db()
    hempen.refresh_from_db()
    assert rope.retired is False
    assert hempen.name == "Hempen rope (50 ft)"
    for child in change.children.all():
        assert child.status == ProposedChange.Status.PENDING


# =============================================================================
# Approving one child alone
# =============================================================================


def test_approve_child_dependent_first_refused_then_works(
    rope_setup, gm_connection, club, club_admin
):
    """Approving the rename first is refused naming the retire child."""
    rope, hempen = rope_setup
    change, _ = _propose(gm_connection, _rope_bundle_children())
    retire_child = change.children.get(temp_id="$retire_rope")
    rename_child = change.children.get(temp_id="$rename")

    with pytest.raises(ChangeNotApplicable) as exc:
        bundle_approve_child(rename_child, club_admin)
    assert "Waiting for: Retire item: Rope ($retire_rope)" in str(exc.value)
    rope.refresh_from_db()
    assert rope.retired is False

    # Approving the retire first unblocks the rename.
    bundle_approve_child(retire_child, club_admin)
    rope.refresh_from_db()
    assert rope.retired is True

    bundle_approve_child(rename_child, club_admin)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    hempen.refresh_from_db()
    assert hempen.name == "Rope"


def test_admin_page_shows_waiting_alert_and_refusal(
    call_view, gm_connection, club, club_admin, rope_setup, client
):
    """The bundle page shows the waiting alert and refuses the dependent child."""
    rope, _ = rope_setup
    change, _ = _propose(gm_connection, _rope_bundle_children())
    rename_child = change.children.get(temp_id="$rename")

    resp = call_view(club_admin, "bundle_detail", club.slug, change.pk, method="get")
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "Waiting for" in body
    assert "Retire item: Rope ($retire_rope)" in body

    resp = call_view(
        club_admin, "bundle_child_approve", club.slug, change.pk, child_pk=rename_child.pk
    )
    assert resp.status_code == 302
    detail = client.get(resp.url)
    assert "Waiting for: Retire item: Rope ($retire_rope)" in detail.content.decode()
    rope.refresh_from_db()
    assert rope.retired is False


# =============================================================================
# Refused shapes
# =============================================================================


def test_duplicate_target_name_refused(rope_setup, gm_connection, club):
    """Two update/retire children targeting the same name are refused, naming both."""
    children = [
        {"temp_id": "$r", "kind": "item_retire", "payload": {"name": "Rope"}},
        {"temp_id": "$u", "kind": "item_update", "payload": {"name": "rope", "value_cp": 5}},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        _propose(gm_connection, children)
    assert "$r" in str(exc.value) and "$u" in str(exc.value)
    assert "Only one update or retire" in str(exc.value)


def test_item_update_with_no_fields_refused(rope_setup, gm_connection, club):
    """An item_update child with only a name is refused."""
    children = [{"temp_id": "$u", "kind": "item_update", "payload": {"name": "Rope"}}]
    with pytest.raises(ChangeInvalid) as exc:
        _propose(gm_connection, children)
    assert "At least one field to change" in str(exc.value)


def test_max_children_still_25_with_item_children(club, gm_connection):
    """The 25-child limit holds with item children mixed in."""
    Item.objects.create(club=club, name="Rope")
    children = [{"temp_id": "$r", "kind": "item_retire", "payload": {"name": "Rope"}}]
    children += [
        {"temp_id": f"$c{i}", "kind": "item_create", "payload": {"name": f"Thing {i}"}}
        for i in range(25)
    ]
    with pytest.raises(ChangeInvalid) as exc:
        _propose(gm_connection, children)
    assert "maximum of 25" in str(exc.value)


def test_ordered_children_puts_name_predecessor_first(rope_setup, gm_connection, club):
    """ordered_children orders by name dependency, not just row id."""
    change, _ = _propose(gm_connection, _rope_bundle_children())
    ordered = ordered_children(change)
    assert [c.temp_id for c in ordered] == ["$retire_rope", "$rename"]


# =============================================================================
# update_pending_proposal with the new children
# =============================================================================


def test_update_pending_adds_retire_child_flat(club, gm_connection, club_admin, rope_setup):
    """update_pending_proposal accepts the flat item_retires key and adds the child."""
    rope, _ = rope_setup
    conn, _ = gm_connection
    change, _ = _propose(
        gm_connection,
        [{"temp_id": "$t", "kind": "item_create", "payload": {"name": "Torch"}}],
        name="Kit",
    )

    updated, changed = update_pending(
        conn,
        change.pk,
        {
            "name": "Kit",
            "items": [{"temp_id": "$t", "name": "Torch"}],
            "item_retires": [{"name": "Rope", "temp_id": "$r"}],
        },
    )
    assert changed is True
    assert updated.added == ["$r"]
    retire_child = updated.children.get(temp_id="$r")
    assert retire_child.kind == "item_retire"
    assert retire_child.status == ProposedChange.Status.PENDING
    assert retire_child.before == {"retired": False}

    approve(updated, club_admin)
    rope.refresh_from_db()
    assert rope.retired is True
    assert Item.objects.for_club(club).filter(name="Torch").exists()


def test_update_pending_changes_pending_item_child(rope_setup, gm_connection, club):
    """A pending item_update child can be changed in place."""
    conn, _ = gm_connection
    change, _ = _propose(gm_connection, _rope_bundle_children())

    updated, changed = update_pending(
        conn,
        change.pk,
        {
            "name": "Rope swap",
            "children": [
                {"temp_id": "$retire_rope", "kind": "item_retire", "payload": {"name": "Rope"}},
                {
                    "temp_id": "$rename",
                    "kind": "item_update",
                    "payload": {"name": "Hempen rope (50 ft)", "new_name": "Rope Coiled"},
                },
            ],
        },
    )
    assert changed is True
    assert updated.changed_list == ["$rename"]
    rename_child = updated.children.get(temp_id="$rename")
    assert rename_child.payload["new_name"] == "Rope Coiled"


def test_update_pending_approved_retire_unchanged_is_noop(
    rope_setup, gm_connection, club, club_admin
):
    """A bundle with an approved retire child stays editable: an unchanged resend is a no-op."""
    conn, _ = gm_connection
    change, _ = _propose(
        gm_connection,
        [
            {"temp_id": "$r", "kind": "item_retire", "payload": {"name": "Rope"}},
            {"temp_id": "$t", "kind": "item_create", "payload": {"name": "Torch"}},
        ],
        name="Kit",
    )
    bundle_approve_child(change.children.get(temp_id="$r"), club_admin)

    updated, changed = update_pending(
        conn,
        change.pk,
        {
            "name": "Kit",
            "children": [
                {"temp_id": "$r", "kind": "item_retire", "payload": {"name": "Rope"}},
                {"temp_id": "$t", "kind": "item_create", "payload": {"name": "Torch"}},
            ],
        },
    )
    assert changed is False
    retire_child = updated.children.get(temp_id="$r")
    assert retire_child.status == ProposedChange.Status.APPROVED


def test_update_pending_approved_retire_changed_refused(
    rope_setup, gm_connection, club, club_admin
):
    """Changing an approved retire child is refused and names the child and status."""
    conn, _ = gm_connection
    change, _ = _propose(
        gm_connection,
        [
            {"temp_id": "$r", "kind": "item_retire", "payload": {"name": "Rope"}},
            {"temp_id": "$t", "kind": "item_create", "payload": {"name": "Torch"}},
        ],
        name="Kit",
    )
    bundle_approve_child(change.children.get(temp_id="$r"), club_admin)

    with pytest.raises(PendingUpdateError) as exc:
        update_pending(
            conn,
            change.pk,
            {
                "name": "Kit",
                "children": [
                    {
                        "temp_id": "$r",
                        "kind": "item_retire",
                        "payload": {"name": "Hempen rope (50 ft)"},
                    },
                    {"temp_id": "$t", "kind": "item_create", "payload": {"name": "Torch"}},
                ],
            },
        )
    assert "$r" in exc.value.errors
    assert "approved" in exc.value.errors["$r"].lower()
    assert "cannot be changed" in exc.value.errors["$r"]


def test_update_pending_approved_retire_then_reordered_children_apply_in_order(
    rope_setup, gm_connection, club, club_admin
):
    """With the retire approved, a resend listing the rename first still validates,
    and approve-all applies in dependency order."""
    rope, hempen = rope_setup
    conn, _ = gm_connection
    change, _ = _propose(gm_connection, _rope_bundle_children())
    bundle_approve_child(change.children.get(temp_id="$retire_rope"), club_admin)

    # Resend with the rename listed BEFORE the approved retire, plus a new child.
    updated, changed = update_pending(
        conn,
        change.pk,
        {
            "name": "Rope swap",
            "children": [
                {
                    "temp_id": "$rename",
                    "kind": "item_update",
                    "payload": {"name": "Hempen rope (50 ft)", "new_name": "Rope"},
                },
                {"temp_id": "$retire_rope", "kind": "item_retire", "payload": {"name": "Rope"}},
                {"temp_id": "$t", "kind": "item_create", "payload": {"name": "Torch"}},
            ],
        },
    )
    assert changed is True
    assert updated.added == ["$t"]

    approve(updated, club_admin)
    updated.refresh_from_db()
    assert updated.status == ProposedChange.Status.APPROVED
    rope.refresh_from_db()
    hempen.refresh_from_db()
    assert rope.retired is True
    assert hempen.name == "Rope"
    assert Item.objects.for_club(club).filter(name="Torch").exists()
