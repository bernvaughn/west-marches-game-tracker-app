"""Tests for starting background entry change kinds."""

import pytest

from agent_access.change_kinds import get
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from character_options.models import Background
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentTemplate,
)


@pytest.fixture
def se_secret(se_club):
    """A valid agent token secret for se_club (game master user)."""
    from accounts.models import Membership, User
    from agent_access.tokens import create_token

    user = User.objects.create_user("se_mcp@example.com", password="pw", display_name="SE MCP")
    Membership.objects.create(user=user, club=se_club, is_game_master=True)
    _conn, secret = create_token(user, se_club, "SE MCP token")
    return secret


# --- Validate tests ---


@pytest.mark.django_db
def test_validate_good(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    assert cleaned["background"] == se_bg_acolyte.name
    assert cleaned["coins_cp"] == 15000
    assert len(cleaned["lines"]) == 1
    assert cleaned["lines"][0]["item_id"] == se_item_sword.pk
    assert cleaned["lines"][0]["quantity"] == 1


@pytest.mark.django_db
def test_validate_unknown_key(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
        "unknown": "foo",
    }
    with pytest.raises(ChangeInvalid, match="unknown"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_bad_coins(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": -100,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match="coins_cp"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_bad_lines(se_club, se_active_template, se_bg_acolyte):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": "not a list",
    }
    with pytest.raises(ChangeInvalid, match="line"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_retired_item(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    se_item_sword.retired = True
    se_item_sword.save()
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match="retired"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_choice_group_of_one(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "weapon"}],
    }
    with pytest.raises(ChangeInvalid, match="needs at least 2 lines"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_51_lines(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    lines = [{"item_id": se_item_sword.pk, "quantity": 1}] * 51
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": lines,
    }
    with pytest.raises(ChangeInvalid, match="50 lines allowed"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_idempotent_revalidate(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned1 = kind.validate(se_club, payload)
    cleaned2 = kind.validate(se_club, cleaned1)
    assert cleaned1 == cleaned2


# --- Missing/inactive background ---


@pytest.mark.django_db
def test_validate_missing_background(se_club, se_active_template, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": "Nonexistent",
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match='There is no active background "Nonexistent"'):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_inactive_background(se_club, se_active_template, se_item_sword):
    Background.objects.create(club=se_club, name="Inactive BG", is_active=False)
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": "Inactive BG",
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match='There is no active background "Inactive BG"'):
        kind.validate(se_club, payload)


# --- Template targeting ---


@pytest.mark.django_db
def test_validate_active_template_default(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    kind = get("starting_background_entry")
    payload = {
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    assert cleaned["template_id"] == se_active_template.pk


@pytest.mark.django_db
def test_validate_named_template_case_insensitive(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_inactive_template
):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name.upper(),
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    assert cleaned["template_id"] == se_active_template.pk


@pytest.mark.django_db
def test_validate_unknown_template_lists_names(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    kind = get("starting_background_entry")
    payload = {
        "template": "Unknown Template",
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match="Unknown starting equipment template"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_preview_inactive_template_shows_not_active(
    se_club, se_inactive_template, se_bg_acolyte, se_item_sword
):
    payload = {
        "template_id": se_inactive_template.pk,
        "template_name": se_inactive_template.name,
        "active_template_id": se_inactive_template.pk,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    change = ProposedChange(club=se_club, kind="starting_background_entry", payload=payload)
    template_name, ctx = preview_for(change)
    assert ctx["not_active"] is True


# --- Club scoping ---


@pytest.mark.django_db
def test_validate_other_club_background(se_club, se_other_club, se_bg_acolyte, se_item_sword):
    # background from other club
    from character_options.models import Background

    # Create a template in other_club
    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other Template", is_active=True
    )
    # Create a background only in se_club
    unique_bg = Background.objects.create(club=se_club, name="Unique BG", is_active=True)
    kind = get("starting_background_entry")
    payload = {
        "template": other_template.name,
        "background": unique_bg.name,  # only exists in se_club
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match="no active background"):
        kind.validate(se_other_club, payload)


@pytest.mark.django_db
def test_validate_other_club_item(se_club, se_other_club, se_bg_acolyte, se_item_sword):
    # item from other club
    # Create a template in other_club
    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other Template", is_active=True
    )
    kind = get("starting_background_entry")
    payload = {
        "template": other_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match="unknown item id"):
        kind.validate(se_other_club, payload)


@pytest.mark.django_db
def test_validate_other_club_template(
    se_club, se_other_club, se_active_template, se_bg_acolyte, se_item_sword
):
    # template from other club
    kind = get("starting_background_entry")
    payload = {
        "template_id": se_active_template.pk,
        "template_name": se_active_template.name,
        "active_template_id": se_active_template.pk,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    with pytest.raises(ChangeInvalid, match="no longer exists"):
        kind.validate(se_other_club, payload)


# --- New validation tests ---


@pytest.mark.django_db
def test_validate_coins_cp_max_int(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    from agent_access.mcp.limits import MAX_INT

    # coins_cp = MAX_INT should pass
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": MAX_INT,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    assert cleaned["coins_cp"] == MAX_INT

    # coins_cp = MAX_INT + 1 should fail
    payload["coins_cp"] = MAX_INT + 1
    with pytest.raises(ChangeInvalid, match="coins_cp must be an integer between"):
        kind.validate(se_club, payload)

    # coins_cp negative should fail
    payload["coins_cp"] = -1
    with pytest.raises(ChangeInvalid, match="coins_cp must be an integer between"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_validate_background_canonical_name(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    kind = get("starting_background_entry")
    # background name with different case should be canonicalized to DB name
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name.lower(),  # different case
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    # cleaned background should be the canonical name (as stored in DB)
    assert cleaned["background"] == se_bg_acolyte.name

    # non-string background should fail
    payload["background"] = 123
    with pytest.raises(ChangeInvalid, match="background is required"):
        kind.validate(se_club, payload)

    # empty string background should fail
    payload["background"] = ""
    with pytest.raises(ChangeInvalid, match="background is required"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_diff_prints_item_names(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_item_armor, se_connection
):
    kind = get("starting_background_entry")
    # Create an existing entry with known items
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_sword, quantity=2
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_armor, quantity=1
    )

    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [
            {"item_id": se_item_sword.pk, "quantity": 3},
            {"item_id": se_item_armor.pk, "quantity": 2},
        ],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    diff_rows = kind.diff(change)
    # Find the Items row
    items_row = next(r for r in diff_rows if r.label == "Items")
    # The before should contain the item names
    assert se_item_sword.name in items_row.before
    assert se_item_armor.name in items_row.before
    # The after should contain the item names
    assert se_item_sword.name in items_row.after
    assert se_item_armor.name in items_row.after
    # Should not contain 'item#'
    assert "item#" not in items_row.before
    assert "item#" not in items_row.after


@pytest.mark.django_db
def test_remove_validate_strict_int(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection
):
    kind = get("starting_background_entry_remove")
    # Create an entry to have a valid entry_id
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    # Valid int should pass
    cleaned = kind.validate(se_club, {"entry_id": entry.pk})
    assert cleaned["entry_id"] == entry.pk

    # bool True should fail
    with pytest.raises(ChangeInvalid, match="entry_id must be an integer"):
        kind.validate(se_club, {"entry_id": True})

    # float should fail
    with pytest.raises(ChangeInvalid, match="entry_id must be an integer"):
        kind.validate(se_club, {"entry_id": 1.5})

    # string should fail
    with pytest.raises(ChangeInvalid, match="entry_id must be an integer"):
        kind.validate(se_club, {"entry_id": "1"})

    # None should fail
    with pytest.raises(ChangeInvalid, match="entry_id is required"):
        kind.validate(se_club, {"entry_id": None})


# --- Apply create ---


@pytest.mark.django_db
def test_apply_create(se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)
    assert before == {}

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    entry = kind.apply(change)
    assert entry.pk is not None
    assert entry.template == se_active_template
    assert entry.background_option == se_bg_acolyte
    assert entry.coins_cp == 15000
    assert entry.lines.count() == 1
    assert change.applied["entry_id"] == entry.pk


# --- Apply replace ---


@pytest.mark.django_db
def test_apply_replace(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_item_armor, se_connection
):
    # Create existing entry
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_sword, quantity=2
    )

    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    entry = kind.apply(change)
    assert entry.pk == existing.pk
    assert entry.coins_cp == 15000
    assert entry.lines.count() == 1
    assert entry.lines.first().item == se_item_armor


# --- Stale refusal: changed entry ---


@pytest.mark.django_db
def test_apply_stale_changed_entry(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_item_armor, se_connection
):
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_sword, quantity=2
    )

    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    # Another process modifies the entry
    existing.coins_cp = 9999
    existing.save()

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    with pytest.raises(ChangeInvalid, match="changed since proposed"):
        kind.apply(change)


# --- Stale refusal: entry created after create proposal ---


@pytest.mark.django_db
def test_apply_stale_entry_created_after_proposal(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection
):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)  # {}

    # Another process creates the entry
    StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    with pytest.raises(ChangeInvalid, match="now has an entry"):
        kind.apply(change)


# --- Stale refusal: template deleted ---


@pytest.mark.django_db
def test_apply_stale_template_deleted(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection
):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    se_active_template.delete()

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    with pytest.raises(ChangeInvalid, match="no longer exists"):
        kind.apply(change)


# --- Undo create ---


@pytest.mark.django_db
def test_undo_create(se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    entry = kind.apply(change)
    change.status = "approved"

    kind.undo(change)
    assert not StartingEquipmentBackgroundEntry.objects.filter(pk=entry.pk).exists()


# --- Undo replace ---


@pytest.mark.django_db
def test_undo_replace(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_item_armor, se_connection
):
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_sword, quantity=2
    )

    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    kind.apply(change)
    change.status = "approved"

    kind.undo(change)
    existing.refresh_from_db()
    assert existing.coins_cp == 5000
    assert existing.lines.count() == 1
    assert existing.lines.first().item == se_item_sword


# --- Undo refusal after edit ---


@pytest.mark.django_db
def test_undo_refusal_after_edit(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_item_armor, se_connection
):
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_sword, quantity=2
    )

    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_armor.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )
    entry = kind.apply(change)
    change.status = "approved"

    # Edit the entry after approval
    entry.coins_cp = 9999
    entry.save()

    with pytest.raises(ChangeNotUndoable, match="edited after"):
        kind.undo(change)


# --- Diff ---


@pytest.mark.django_db
def test_diff_rows(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
    )
    rows = kind.diff(change)
    labels = [r.label for r in rows]
    assert "Template" in labels
    assert "Background" in labels
    assert "Coins" in labels
    assert "Items" in labels


# --- Preview and summary ---


@pytest.mark.django_db
def test_preview_and_summary(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
    )
    template_name, ctx = preview_for(change)
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert "before_blocks" in ctx
    assert "after_blocks" in ctx

    from agent_access.change_kinds.starting_background_entry import summary as kind_summary

    summary_text = kind_summary(change)
    assert "Background entry:" in summary_text
    assert se_bg_acolyte.name in summary_text
    assert se_active_template.name in summary_text


# --- Admin edit ---


@pytest.mark.django_db
def test_admin_edit_revalidates(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection, club_admin
):
    from agent_access.services.changes import approve, edit

    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange.objects.create(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
        status="pending",
    )

    # Edit: change coins_cp (full payload re-post, as the admin edit form does)
    edited = {**cleaned, "coins_cp": 20000}
    edit(change, club_admin, edited)
    # Approve with edited payload
    approve(change, club_admin, edited_raw=edited)
    change.refresh_from_db()
    entry = StartingEquipmentBackgroundEntry.objects.get(
        template=se_active_template, background_option=se_bg_acolyte
    )
    assert entry.coins_cp == 20000


# --- Remove kind tests ---


@pytest.mark.django_db
def test_remove_validate_good(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    payload = {"entry_id": entry.pk}
    cleaned = kind.validate(se_club, payload)
    assert cleaned["entry_id"] == entry.pk


@pytest.mark.django_db
def test_remove_validate_unknown_entry(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    kind = get("starting_background_entry_remove")
    payload = {"entry_id": 99999}
    with pytest.raises(ChangeInvalid, match="No starting background entry with id 99999"):
        kind.validate(se_club, payload)


@pytest.mark.django_db
def test_remove_validate_other_club_entry(
    se_club, se_other_club, se_active_template, se_bg_acolyte, se_item_sword
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    kind = get("starting_background_entry_remove")
    payload = {"entry_id": entry.pk}
    with pytest.raises(ChangeInvalid, match="No starting background entry with id"):
        kind.validate(se_other_club, payload)


@pytest.mark.django_db
def test_remove_apply(se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    payload = {"entry_id": entry.pk}
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
        status="pending",
    )
    template = kind.apply(change)
    assert template == se_active_template
    assert not StartingEquipmentBackgroundEntry.objects.filter(pk=entry.pk).exists()
    assert change.applied["removed"] is True
    assert change.applied["background"] == se_bg_acolyte.name


@pytest.mark.django_db
def test_remove_stale_refusal(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    payload = {"entry_id": entry.pk}
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    # Modify entry
    entry.coins_cp = 9999
    entry.save()

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
        status="pending",
    )
    with pytest.raises(ChangeInvalid, match="changed since proposed"):
        kind.apply(change)


@pytest.mark.django_db
def test_remove_undo(se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    payload = {"entry_id": entry.pk}
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
        status="pending",
    )
    kind.apply(change)
    change.status = "approved"

    kind.undo(change)
    recreated = StartingEquipmentBackgroundEntry.objects.get(
        template=se_active_template, background_option=se_bg_acolyte
    )
    assert recreated.coins_cp == 5000
    assert recreated.lines.count() == 1


@pytest.mark.django_db
def test_remove_undo_refusal_when_entry_recreated(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_connection
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    payload = {"entry_id": entry.pk}
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        connection=se_connection,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
        status="pending",
    )
    kind.apply(change)
    change.status = "approved"

    # Recreate an entry for same background before undo
    StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=1000,
    )

    with pytest.raises(ChangeNotUndoable, match="already exists"):
        kind.undo(change)


# --- Replace diff and preview show real before names ---


@pytest.mark.django_db
def test_replace_diff_before_shows_template_and_background(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_sword, quantity=2
    )

    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
    )
    rows = kind.diff(change)
    by_label = {r.label: r for r in rows}
    assert by_label["Template"].before == se_active_template.name
    assert by_label["Template"].after == se_active_template.name
    assert by_label["Background"].before == se_bg_acolyte.name
    assert by_label["Background"].after == se_bg_acolyte.name


@pytest.mark.django_db
def test_replace_preview_shows_before_and_after(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_sword, quantity=2
    )

    kind = get("starting_background_entry")
    payload = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
    }
    cleaned = kind.validate(se_club, payload)
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry",
        payload=cleaned,
        before=before,
    )
    template_name, ctx = preview_for(change)
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert len(ctx["before_blocks"]) == 1
    assert len(ctx["after_blocks"]) == 1
    assert ctx["not_active"] is False


# --- Remove validate carries template/background keys ---


@pytest.mark.django_db
def test_remove_validate_carries_template_and_background(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    cleaned = kind.validate(se_club, {"entry_id": entry.pk})
    assert cleaned["entry_id"] == entry.pk
    assert cleaned["template_id"] == se_active_template.pk
    assert cleaned["template_name"] == se_active_template.name
    assert cleaned["background"] == se_bg_acolyte.name

    # Idempotent: re-validating the cleaned output returns the same payload.
    assert kind.validate(se_club, cleaned) == cleaned

    # Ignores edited template_name / background: always derived from the entry.
    edited = {**cleaned, "template_name": "Edited Template", "background": "Edited BG"}
    redone = kind.validate(se_club, edited)
    assert redone["template_name"] == se_active_template.name
    assert redone["background"] == se_bg_acolyte.name


# --- Remove summary names background and template ---


@pytest.mark.django_db
def test_remove_summary_names_background_and_template(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    cleaned = kind.validate(se_club, {"entry_id": entry.pk})
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
    )
    from agent_access.change_kinds.starting_background_entry_remove import (
        summary as remove_summary,
    )

    text = remove_summary(change)
    assert "Remove background entry:" in text
    assert se_bg_acolyte.name in text
    assert se_active_template.name in text


# --- Remove diff rows show template and background ---


@pytest.mark.django_db
def test_remove_diff_rows_show_template_and_background(
    se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    cleaned = kind.validate(se_club, {"entry_id": entry.pk})
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
    )
    rows = kind.diff(change)
    by_label = {r.label: r for r in rows}
    assert by_label["Template"].before == se_active_template.name
    assert by_label["Background"].before == se_bg_acolyte.name


# --- Remove preview: one before block, no after block ---


@pytest.mark.django_db
def test_remove_preview_one_before_block(se_club, se_active_template, se_bg_acolyte, se_item_sword):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    cleaned = kind.validate(se_club, {"entry_id": entry.pk})
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
    )
    template_name, ctx = preview_for(change)
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert len(ctx["before_blocks"]) == 1
    assert len(ctx["after_blocks"]) == 0
    assert ctx["not_active"] is False


# --- Remove preview with inactive template shows not_active True ---


@pytest.mark.django_db
def test_remove_preview_inactive_template_not_active(
    se_club, se_inactive_template, se_bg_acolyte, se_item_sword
):
    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_inactive_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    kind = get("starting_background_entry_remove")
    cleaned = kind.validate(se_club, {"entry_id": entry.pk})
    before = kind.snapshot(se_club, cleaned)

    change = ProposedChange(
        club=se_club,
        kind="starting_background_entry_remove",
        payload=cleaned,
        before=before,
    )
    template_name, ctx = preview_for(change)
    assert ctx["not_active"] is True


# --- MCP tool tests ---


@pytest.mark.django_db
def test_propose_starting_background_entry_mcp(
    mcp, se_secret, se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    secret = se_secret
    payload = {
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
        "template": se_active_template.name,
    }
    status, result = mcp(secret, "propose_starting_background_entry", **payload)
    assert status == 200
    assert result["isError"] is False
    assert "proposed_change_id" in result["structuredContent"]


@pytest.mark.django_db
def test_propose_starting_background_entry_idempotency(
    mcp, se_secret, se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    secret = se_secret
    payload = {
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
        "template": se_active_template.name,
        "idempotency_key": "test-key-123",
    }
    # First call
    status, result = mcp(secret, "propose_starting_background_entry", **payload)
    assert status == 200
    pid1 = result["structuredContent"]["proposed_change_id"]
    # Second call with same key should return same proposal
    status, result = mcp(secret, "propose_starting_background_entry", **payload)
    assert status == 200
    assert result["structuredContent"]["proposed_change_id"] == pid1


@pytest.mark.django_db
def test_propose_starting_background_entry_pending_cap(
    mcp, se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    from accounts.models import Membership, User
    from agent_access.models import ProposedChange
    from agent_access.tokens import create_token

    user = User.objects.create_user("se_cap@example.com", password="pw", display_name="SE Cap")
    Membership.objects.create(user=user, club=se_club, is_game_master=True)
    conn, secret = create_token(user, se_club, "SE Cap token")
    # Create 20 pending proposals on the same connection
    for _i in range(20):
        ProposedChange.objects.create(
            club=se_club,
            connection=conn,
            kind="starting_background_entry",
            payload={
                "template_id": se_active_template.pk,
                "background": se_bg_acolyte.name,
                "coins_cp": 1000,
                "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
            },
            before={},
            status="pending",
        )
    # 21st should fail
    payload = {
        "background": se_bg_acolyte.name,
        "coins_cp": 15000,
        "lines": [{"item_id": se_item_sword.pk, "quantity": 1}],
        "template": se_active_template.name,
    }
    status, result = mcp(secret, "propose_starting_background_entry", **payload)
    assert status == 200
    assert result.get("isError") is True
    assert "pending" in result["content"][0]["text"].lower()


@pytest.mark.django_db
def test_propose_starting_background_entry_remove_mcp(
    mcp, se_secret, se_club, se_active_template, se_bg_acolyte, se_item_sword
):
    secret = se_secret

    entry = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template,
        background_option=se_bg_acolyte,
        coins_cp=5000,
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=entry, item=se_item_sword, quantity=1
    )

    status, result = mcp(secret, "propose_starting_background_entry_remove", entry_id=entry.pk)
    assert status == 200
    assert result["isError"] is False
    assert "proposed_change_id" in result["structuredContent"]
