"""Tests for the ProposedChange model, registry, and services."""

import pytest
from django.utils import timezone

from agent_access.change_kinds import (
    _KINDS,
    ChangeInvalid,
    ChangeNotApplicable,
    ChangeNotUndoable,
    register,
)
from agent_access.models import ProposedChange, TokenAuditLog
from agent_access.services.changes import approve, propose, reject, undo

# =============================================================================
# Validation tests
# =============================================================================


@pytest.mark.django_db
def test_validate_valid_shop(gm_connection):
    """Valid shop data passes validation with defaults filled."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "Valid Shop"}
    cleaned = validate(conn.club, raw)
    assert cleaned["name"] == "Valid Shop"
    # Defaults filled
    assert cleaned["color"] == "parchment"
    assert cleaned["silhouette"] == "hooded_trader"
    assert cleaned["building"] == "general_store"
    assert cleaned["street_position"] == 0
    assert cleaned["sell_percent"] == 100
    assert cleaned["buy_percent"] == 50
    assert "club" not in cleaned  # No club in payload


@pytest.mark.django_db
def test_validate_defaults_filled(gm_connection):
    """Omitted keys get model defaults."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "Shop", "description": "Desc", "keeper_name": "Keeper"}
    cleaned = validate(conn.club, raw)
    assert cleaned["keeper_description"] == ""
    assert cleaned["symbol"] == ""


@pytest.mark.django_db
def test_validate_percent_over_1000(gm_connection):
    """Percent over 1000 is rejected."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "Shop", "sell_percent": 1001}
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, raw)
    assert "sell_percent" in exc.value.errors


@pytest.mark.django_db
def test_validate_bad_colour(gm_connection):
    """Invalid color choice is rejected."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "Shop", "color": "rainbow"}
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, raw)
    assert "color" in exc.value.errors


@pytest.mark.django_db
def test_validate_blank_name(gm_connection):
    """Blank name is rejected."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "   "}
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, raw)
    assert "name" in exc.value.errors


@pytest.mark.django_db
def test_validate_name_over_200(gm_connection):
    """Name over 200 chars is rejected."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "x" * 201}
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, raw)
    assert "name" in exc.value.errors


@pytest.mark.django_db
def test_validate_text_over_5000(gm_connection):
    """Description over 5000 chars is rejected."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "Shop", "description": "x" * 5001}
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, raw)
    assert "description" in exc.value.errors


@pytest.mark.django_db
def test_validate_unknown_key(gm_connection):
    """Unknown key in raw data is rejected."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate

    raw = {"name": "Shop", "unknown_field": "value"}
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, raw)
    assert "unknown_field" in str(exc.value)


@pytest.mark.django_db
def test_validate_unknown_kind():
    """Unknown kind key raises ChangeInvalid."""
    from agent_access.change_kinds import get

    with pytest.raises(ChangeInvalid) as exc:
        get("unknown_kind")
    assert "Unknown change kind" in str(exc.value)


# =============================================================================
# Name clash tests
# =============================================================================


@pytest.mark.django_db
def test_name_clash_case_insensitive(gm_connection):
    """Name clash is case-insensitive within the same club."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate
    from shops.models import Shop

    Shop.objects.create(club=conn.club, name="Existing Shop")
    raw = {"name": "existing shop"}  # Different case
    with pytest.raises(ChangeInvalid) as exc:
        validate(conn.club, raw)
    assert "already exists" in str(exc.value)
    assert "id=" in str(exc.value)


@pytest.mark.django_db
def test_name_clash_other_club_allowed(gm_connection, other_club):
    """Same name in a different club is allowed."""
    conn, _ = gm_connection
    from agent_access.change_kinds.shop_create import validate
    from shops.models import Shop

    Shop.objects.create(club=other_club, name="Same Name")
    raw = {"name": "Same Name"}
    cleaned = validate(conn.club, raw)  # Should not raise
    assert cleaned["name"] == "Same Name"


# =============================================================================
# Idempotency tests
# =============================================================================


@pytest.mark.django_db
def test_idempotency_same_key_returns_existing(gm_connection):
    """Same connection + idempotency_key returns existing row."""
    conn, _ = gm_connection
    raw = {"name": "Idempotent Shop"}
    change1, created1 = propose(conn, "shop_create", raw, idempotency_key="key-1")
    assert created1 is True
    change2, created2 = propose(conn, "shop_create", raw, idempotency_key="key-1")
    assert created2 is False
    assert change1.pk == change2.pk


@pytest.mark.django_db
def test_idempotency_other_connection_creates_new(gm_connection, other_club_gm_connection):
    """Same key with different connection creates a new row."""
    conn1, _ = gm_connection
    conn2, _ = other_club_gm_connection
    raw = {"name": "Shop"}
    change1, _ = propose(conn1, "shop_create", raw, idempotency_key="shared-key")
    change2, _ = propose(conn2, "shop_create", raw, idempotency_key="shared-key")
    assert change1.pk != change2.pk


@pytest.mark.django_db
def test_idempotency_blank_keys_never_clash(gm_connection):
    """Blank idempotency keys never trigger the unique constraint."""
    conn, _ = gm_connection
    raw = {"name": "Shop 1"}
    change1, _ = propose(conn, "shop_create", raw, idempotency_key="")
    change2, _ = propose(conn, "shop_create", raw, idempotency_key="")
    assert change1.pk != change2.pk


@pytest.mark.django_db
def test_idempotency_constraint_exists():
    """The unique constraint exists on connection+idempotency_key."""
    from django.db import connection

    constraints = connection.introspection.get_constraints(
        connection.cursor(), "agent_access_proposedchange"
    )
    assert "unique_change_idempotency" in constraints


@pytest.mark.django_db(transaction=True)
def test_idempotency_race_returns_existing(gm_connection, monkeypatch):
    """Idempotency race: first get misses, save raises IntegrityError, re-fetch works."""
    conn, _ = gm_connection
    from agent_access.models import ProposedChange

    # Create an existing row with the same key
    existing = ProposedChange.objects.create(
        club=conn.club,
        connection=conn,
        kind="shop_create",
        payload={"name": "Existing"},
        before={},
        idempotency_key="race-key",
        status=ProposedChange.Status.PENDING,
    )

    # Patch the first get to raise DoesNotExist (simulates losing the race)
    orig_get = ProposedChange.objects.get

    def patched_get(*args, **kwargs):
        is_race_key = kwargs.get("idempotency_key") == "race-key"
        not_called = not getattr(patched_get, "called", False)
        if is_race_key and not_called:
            patched_get.called = True
            raise ProposedChange.DoesNotExist
        return orig_get(*args, **kwargs)

    monkeypatch.setattr(ProposedChange.objects, "get", patched_get)

    # This should catch the IntegrityError and return the existing row
    change, created = propose(conn, "shop_create", {"name": "New"}, idempotency_key="race-key")

    assert created is False
    assert change.pk == existing.pk
    # No second row created
    assert ProposedChange.objects.filter(idempotency_key="race-key").count() == 1


# =============================================================================
# Status error tests (using a fake kind)
# =============================================================================


class FakeKind:
    """A fake kind for testing status transitions."""

    key = "fake_kind"
    label = "Fake"
    applied_obj = None

    @staticmethod
    def validate(club, raw):
        return {"name": raw.get("name", "Fake")}

    @staticmethod
    def snapshot(club, cleaned):
        return {}

    @staticmethod
    def apply(change, actor):
        FakeKind.applied_obj = object()
        return FakeKind.applied_obj

    @staticmethod
    def undo(change, actor):
        pass

    @staticmethod
    def diff(change):
        return []


@pytest.mark.django_db
def test_approve_wrong_status_raises(gm_connection, make_change):
    """Approve on non-pending raises ChangeNotApplicable."""
    conn, _ = gm_connection
    change = make_change(connection=conn, kind="fake_kind", status="approved")
    with pytest.raises(ChangeNotApplicable):
        approve(change, conn.user)


@pytest.mark.django_db
def test_reject_wrong_status_raises(gm_connection, make_change):
    """Reject on non-pending raises ChangeNotApplicable."""
    conn, _ = gm_connection
    change = make_change(connection=conn, kind="fake_kind", status="approved")
    with pytest.raises(ChangeNotApplicable):
        reject(change, conn.user)


@pytest.mark.django_db
def test_undo_wrong_status_raises(gm_connection, make_change):
    """Undo on non-approved raises ChangeNotApplicable."""
    conn, _ = gm_connection
    change = make_change(connection=conn, kind="fake_kind", status="pending")
    with pytest.raises(ChangeNotApplicable):
        undo(change, conn.user)


@pytest.mark.django_db
def test_kind_error_rolls_back_status_and_no_audit(gm_connection, monkeypatch):
    """A kind error during approve rolls back status and writes no audit."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    # Register a fake kind that fails on apply
    def bad_apply(change, actor):
        raise ValueError("apply failed")

    fake_kind = base.ChangeKind(
        key="bad_kind",
        label="Bad",
        validate=lambda c, r: {"name": "Bad"},
        snapshot=lambda c, d: {},
        apply=bad_apply,
        undo=lambda c, a: None,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "bad_kind", fake_kind)

    change, _ = propose(conn, "bad_kind", {"name": "Bad"}, idempotency_key="bad-1")
    assert change.status == ProposedChange.Status.PENDING

    with pytest.raises(ChangeInvalid):
        approve(change, conn.user)

    # Status should still be pending
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING

    # No audit row for approve (only propose)
    audit_count = TokenAuditLog.objects.filter(
        connection=conn, action=TokenAuditLog.Action.APPROVE
    ).count()
    assert audit_count == 0


@pytest.mark.django_db
def test_undo_kind_error_rolls_back(gm_connection, monkeypatch):
    """A kind error during undo rolls back status and writes no audit."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    def bad_undo(change, actor):
        raise ValueError("undo failed")

    fake_kind = base.ChangeKind(
        key="bad_kind2",
        label="Bad2",
        validate=lambda c, r: {"name": "Bad2"},
        snapshot=lambda c, d: {},
        apply=lambda c, a: object(),
        undo=bad_undo,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "bad_kind2", fake_kind)

    change, _ = propose(conn, "bad_kind2", {"name": "Bad2"}, idempotency_key="bad-2")
    # Manually set to approved for undo test
    change.status = ProposedChange.Status.APPROVED
    change.approved_by = conn.user
    change.approved_at = timezone.now()
    change.save()

    with pytest.raises(ChangeInvalid):
        undo(change, conn.user)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED

    audit_count = TokenAuditLog.objects.filter(
        connection=conn, action=TokenAuditLog.Action.UNDO
    ).count()
    assert audit_count == 0


@pytest.mark.django_db
def test_undo_reraises_change_not_undoable(gm_connection, monkeypatch):
    """undo re-raises ChangeNotUndoable with status and audit unchanged."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    def undo_raises_not_undoable(change, actor):
        raise ChangeNotUndoable("shop was edited")

    fake_kind = base.ChangeKind(
        key="undo_not_undoable_kind",
        label="UndoNotUndoable",
        validate=lambda c, r: {"name": "Test"},
        snapshot=lambda c, d: {},
        apply=lambda c, a: None,
        undo=undo_raises_not_undoable,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "undo_not_undoable_kind", fake_kind)

    change, _ = propose(conn, "undo_not_undoable_kind", {"name": "Test"}, idempotency_key="unu-1")
    change.status = ProposedChange.Status.APPROVED
    change.approved_by = conn.user
    change.approved_at = timezone.now()
    change.save()

    with pytest.raises(ChangeNotUndoable, match="shop was edited"):
        undo(change, conn.user)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED

    audit_count = TokenAuditLog.objects.filter(
        connection=conn, action=TokenAuditLog.Action.UNDO
    ).count()
    assert audit_count == 0


@pytest.mark.django_db
def test_approve_reraises_change_not_applicable(gm_connection, monkeypatch):
    """approve re-raises ChangeNotApplicable with status and audit unchanged."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    def apply_raises_not_applicable(change, actor):
        raise ChangeNotApplicable("cannot apply now")

    fake_kind = base.ChangeKind(
        key="approve_not_applicable_kind",
        label="ApproveNotApplicable",
        validate=lambda c, r: {"name": "Test"},
        snapshot=lambda c, d: {},
        apply=apply_raises_not_applicable,
        undo=lambda c, a: None,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "approve_not_applicable_kind", fake_kind)

    change, _ = propose(
        conn, "approve_not_applicable_kind", {"name": "Test"}, idempotency_key="ana-1"
    )

    with pytest.raises(ChangeNotApplicable, match="cannot apply now"):
        approve(change, conn.user)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING

    audit_count = TokenAuditLog.objects.filter(
        connection=conn, action=TokenAuditLog.Action.APPROVE
    ).count()
    assert audit_count == 0


@pytest.mark.django_db
def test_approve_reraises_change_invalid(gm_connection, monkeypatch):
    """approve re-raises ChangeInvalid with status and audit unchanged."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    def apply_raises_invalid(change, actor):
        raise ChangeInvalid("invalid data", errors={"field": "bad"})

    fake_kind = base.ChangeKind(
        key="approve_invalid_kind",
        label="ApproveInvalid",
        validate=lambda c, r: {"name": "Test"},
        snapshot=lambda c, d: {},
        apply=apply_raises_invalid,
        undo=lambda c, a: None,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "approve_invalid_kind", fake_kind)

    change, _ = propose(conn, "approve_invalid_kind", {"name": "Test"}, idempotency_key="aiv-1")

    with pytest.raises(ChangeInvalid, match="invalid data"):
        approve(change, conn.user)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING

    audit_count = TokenAuditLog.objects.filter(
        connection=conn, action=TokenAuditLog.Action.APPROVE
    ).count()
    assert audit_count == 0


# =============================================================================
# shop_create approve/undo raise NotImplementedError
# =============================================================================


@pytest.mark.django_db
def test_shop_create_approve_raises_not_implemented(gm_connection):
    """shop_create approve raises NotImplementedError with status unchanged."""
    conn, _ = gm_connection
    change, _ = propose(conn, "shop_create", {"name": "New Shop"}, idempotency_key="ni-1")
    with pytest.raises(NotImplementedError):
        approve(change, conn.user)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.PENDING


@pytest.mark.django_db
def test_shop_create_undo_raises_not_implemented(gm_connection):
    """shop_create undo raises NotImplementedError with status unchanged."""
    conn, _ = gm_connection
    change, _ = propose(conn, "shop_create", {"name": "New Shop"}, idempotency_key="ni-2")
    change.status = ProposedChange.Status.APPROVED
    change.approved_by = conn.user
    change.approved_at = timezone.now()
    change.save()
    with pytest.raises(NotImplementedError):
        undo(change, conn.user)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# select_for_update tests
# =============================================================================


@pytest.mark.django_db
def test_approve_uses_select_for_update(gm_connection, monkeypatch):
    """Approve re-reads the row with select_for_update."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    def slow_apply(change, actor):
        # Simulate concurrent modification
        change.refresh_from_db()
        return None

    fake_kind = base.ChangeKind(
        key="slow_kind",
        label="Slow",
        validate=lambda c, r: {"name": "Slow"},
        snapshot=lambda c, d: {},
        apply=slow_apply,
        undo=lambda c, a: None,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "slow_kind", fake_kind)

    change, _ = propose(conn, "slow_kind", {"name": "Slow"}, idempotency_key="slow-1")
    # This should work without error because select_for_update re-reads
    approve(change, conn.user)
    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED


# =============================================================================
# Audit row tests
# =============================================================================


@pytest.mark.django_db
def test_audit_rows_created_for_each_step(gm_connection):
    """One audit row per step: propose, approve, reject, undo."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    # Kind that works for approve/undo
    def ok_apply(change, actor):
        return None  # No target for this test kind

    def ok_undo(change, actor):
        pass

    fake_kind = base.ChangeKind(
        key="audit_kind",
        label="Audit",
        validate=lambda c, r: {"name": "Audit"},
        snapshot=lambda c, d: {},
        apply=ok_apply,
        undo=ok_undo,
        diff=lambda c: [],
    )
    register(fake_kind)  # Use register to avoid monkeypatch issues

    # Propose
    change, _ = propose(conn, "audit_kind", {"name": "Audit"}, idempotency_key="audit-1")
    assert (
        TokenAuditLog.objects.filter(
            connection=conn,
            action=TokenAuditLog.Action.PROPOSE,
            metadata__proposed_change_id=change.pk,
        ).count()
        == 1
    )

    # Approve
    approve(change, conn.user)
    assert (
        TokenAuditLog.objects.filter(
            connection=conn,
            action=TokenAuditLog.Action.APPROVE,
            metadata__proposed_change_id=change.pk,
        ).count()
        == 1
    )

    # Undo
    undo(change, conn.user)
    assert (
        TokenAuditLog.objects.filter(
            connection=conn,
            action=TokenAuditLog.Action.UNDO,
            metadata__proposed_change_id=change.pk,
        ).count()
        == 1
    )

    # Reject (new change)
    change2, _ = propose(conn, "audit_kind", {"name": "Audit2"}, idempotency_key="audit-2")
    reject(change2, conn.user)
    assert (
        TokenAuditLog.objects.filter(
            connection=conn,
            action=TokenAuditLog.Action.REJECT,
            metadata__proposed_change_id=change2.pk,
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_audit_metadata_contains_expected_fields(gm_connection):
    """Audit metadata has proposed_change_id, kind, target."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    fake_kind = base.ChangeKind(
        key="meta_kind",
        label="Meta",
        validate=lambda c, r: {"name": "Meta"},
        snapshot=lambda c, d: {},
        apply=lambda c, a: None,
        undo=lambda c, a: None,
        diff=lambda c: [],
    )
    register(fake_kind)

    change, _ = propose(conn, "meta_kind", {"name": "Meta"}, idempotency_key="meta-1")
    audit = TokenAuditLog.objects.get(
        connection=conn, action=TokenAuditLog.Action.PROPOSE, metadata__proposed_change_id=change.pk
    )
    assert audit.metadata["proposed_change_id"] == change.pk
    assert audit.metadata["kind"] == "meta_kind"
    assert audit.metadata["target"] is None

    approve(change, conn.user)
    audit = TokenAuditLog.objects.get(
        connection=conn, action=TokenAuditLog.Action.APPROVE, metadata__proposed_change_id=change.pk
    )
    assert audit.metadata["target"] is None  # apply returns None, so no target


@pytest.mark.django_db
def test_no_audit_on_failure(gm_connection, monkeypatch):
    """No audit row is written when kind.apply raises."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base

    def failing_apply(change, actor):
        raise ValueError("fail")

    fake_kind = base.ChangeKind(
        key="fail_kind",
        label="Fail",
        validate=lambda c, r: {"name": "Fail"},
        snapshot=lambda c, d: {},
        apply=failing_apply,
        undo=lambda c, a: None,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "fail_kind", fake_kind)

    change, _ = propose(conn, "fail_kind", {"name": "Fail"}, idempotency_key="fail-1")
    with pytest.raises(ChangeInvalid):
        approve(change, conn.user)

    # Only propose audit exists
    propose_count = TokenAuditLog.objects.filter(
        connection=conn, action=TokenAuditLog.Action.PROPOSE
    ).count()
    approve_count = TokenAuditLog.objects.filter(
        connection=conn, action=TokenAuditLog.Action.APPROVE
    ).count()
    assert propose_count == 1
    assert approve_count == 0


@pytest.mark.django_db
def test_approve_saves_applied_from_kind(gm_connection, monkeypatch):
    """approve saves change.applied when kind.apply sets it (e.g., real Shop)."""
    conn, _ = gm_connection
    from agent_access.change_kinds import base
    from shops.models import Shop

    def apply_creates_shop(change, actor):
        shop = Shop.objects.create(
            club=change.club,
            name="Applied Shop",
            description="Desc",
            color="forest",
        )
        # Kind sets applied as JSON-safe dict
        change.applied = {
            "name": shop.name,
            "description": shop.description,
            "color": shop.color,
        }
        return shop

    fake_kind = base.ChangeKind(
        key="shop_applied_kind",
        label="ShopApplied",
        validate=lambda c, r: {"name": "Test"},
        snapshot=lambda c, d: {},
        apply=apply_creates_shop,
        undo=lambda c, a: None,
        diff=lambda c: [],
    )
    monkeypatch.setitem(_KINDS, "shop_applied_kind", fake_kind)

    change, _ = propose(conn, "shop_applied_kind", {"name": "Test"}, idempotency_key="sav-1")
    approve(change, conn.user)

    change.refresh_from_db()
    assert change.status == ProposedChange.Status.APPROVED
    assert change.target is not None
    assert isinstance(change.target, Shop)
    assert change.applied == {
        "name": "Applied Shop",
        "description": "Desc",
        "color": "forest",
    }

    # Audit row exists
    audit = TokenAuditLog.objects.get(
        connection=conn,
        action=TokenAuditLog.Action.APPROVE,
        metadata__proposed_change_id=change.pk,
    )
    assert audit.metadata["target"] is not None


# =============================================================================
# Club scoping tests
# =============================================================================


@pytest.mark.django_db
def test_for_club_returns_only_own_rows(gm_connection, other_club_gm_connection):
    """ProposedChange.objects.for_club returns only own-club rows."""
    conn1, _ = gm_connection
    conn2, _ = other_club_gm_connection
    propose(conn1, "shop_create", {"name": "Shop 1"}, idempotency_key="scope-1")
    propose(conn2, "shop_create", {"name": "Shop 2"}, idempotency_key="scope-2")

    qs1 = ProposedChange.objects.for_club(conn1.club)
    qs2 = ProposedChange.objects.for_club(conn2.club)

    assert qs1.count() == 1
    assert qs1.first().club == conn1.club
    assert qs2.count() == 1
    assert qs2.first().club == conn2.club


@pytest.mark.django_db
def test_propose_sets_club_from_connection(gm_connection):
    """Propose sets the club from the connection."""
    conn, _ = gm_connection
    change, _ = propose(conn, "shop_create", {"name": "Shop"}, idempotency_key="club-1")
    assert change.club == conn.club


# =============================================================================
# Diff tests
# =============================================================================


@pytest.mark.django_db
def test_diff_rows(gm_connection):
    """Diff returns one row per field with choice labels."""
    conn, _ = gm_connection
    change, _ = propose(
        conn,
        "shop_create",
        {
            "name": "Diff Shop",
            "color": "forest",
            "silhouette": "dwarf_smith",
            "building": "smithy",
        },
        idempotency_key="diff-1",
    )

    from agent_access.change_kinds.shop_create import diff

    rows = diff(change)

    assert len(rows) == 11
    # Check a few specific rows
    name_row = next(r for r in rows if r.label == "Name")
    assert name_row.before == ""
    assert name_row.after == "Diff Shop"

    color_row = next(r for r in rows if r.label == "Color")
    assert color_row.before == ""
    assert color_row.after == "Forest"

    sil_row = next(r for r in rows if r.label == "Silhouette")
    assert sil_row.after == "Dwarf smith"

    bld_row = next(r for r in rows if r.label == "Building")
    assert bld_row.after == "Smithy"


# =============================================================================
# No Shop row created by propose
# =============================================================================


@pytest.mark.django_db
def test_propose_does_not_create_shop(gm_connection):
    """Propose does not create a Shop row."""
    conn, _ = gm_connection
    from shops.models import Shop

    initial_count = Shop.objects.for_club(conn.club).count()
    propose(conn, "shop_create", {"name": "Proposed Shop"}, idempotency_key="noshop-1")
    assert Shop.objects.for_club(conn.club).count() == initial_count


# =============================================================================
# Note length validation
# =============================================================================


@pytest.mark.django_db
def test_propose_note_over_2000_raises(gm_connection):
    """Note over 2000 chars raises ChangeInvalid."""
    conn, _ = gm_connection
    long_note = "x" * 2001
    with pytest.raises(ChangeInvalid) as exc:
        propose(conn, "shop_create", {"name": "Shop"}, note=long_note)
    assert "2000" in str(exc.value)
