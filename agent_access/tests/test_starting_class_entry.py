"""Tests for the starting class entry change kinds (A43, A44)."""

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from agent_access.change_kinds import get
from agent_access.change_kinds import starting_class_entry as entry_kind_module
from agent_access.change_kinds import starting_class_entry_remove as remove_kind_module
from agent_access.change_kinds.base import ChangeInvalid, ChangeNotUndoable
from agent_access.models import ProposedChange
from agent_access.previews import preview_for
from agent_access.services import changes as changes_service
from agent_access.tokens import create_token
from starting_equipment.models import (
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)

pytestmark = pytest.mark.django_db

ENTRY = "starting_class_entry"
REMOVE = "starting_class_entry_remove"


@pytest.fixture
def se_secret(se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "SE MCP")
    return secret


@pytest.fixture
def se_admin(se_club):
    user = User.objects.create_user("se-admin@example.com", password="pw", display_name="SE Admin")
    Membership.objects.create(user=user, club=se_club, is_club_admin=True)
    return user


def _propose(connection, raw, kind=ENTRY, **kwargs):
    return changes_service.propose(connection, kind, raw, **kwargs)[0]


def _raw(se_item_sword=None, **kwargs):
    raw = {
        "class_name": "Fighter",
        "min_level": 1,
        "max_level": 5,
        "coins_cp": 500,
    }
    if se_item_sword is not None and "lines" not in kwargs:
        raw["lines"] = [{"item_id": se_item_sword.pk, "quantity": 1}]
    raw.update(kwargs)
    return raw


def _make_entry(template, class_option, min_level=1, max_level=5, coins_cp=500, lines=None):
    entry = StartingEquipmentClassEntry.objects.create(
        template=template,
        class_option=class_option,
        min_level=min_level,
        max_level=max_level,
        coins_cp=coins_cp,
    )
    for line in lines or []:
        StartingEquipmentClassLine.objects.create(
            class_entry=entry,
            item_id=line["item_id"],
            quantity=line.get("quantity", 1),
            is_choice=bool(line.get("choice_group")),
            choice_group=line.get("choice_group", ""),
        )
    return entry


def _entry_lines(entry):
    return [
        {"item_id": line.item_id, "quantity": line.quantity, "choice_group": line.choice_group}
        for line in entry.lines.order_by("id")
    ]


# --- validate ---------------------------------------------------------------


def test_validate_matches_existing_by_class_and_range(
    se_club, se_active_template, se_class_fighter, se_item_sword
):
    entry = _make_entry(
        se_active_template, se_class_fighter, lines=[{"item_id": se_item_sword.pk, "quantity": 2}]
    )
    kind = get(ENTRY)
    cleaned = kind.validate(se_club, _raw(se_item_sword, class_name="fighter"))
    assert cleaned["entry_id"] == entry.pk
    assert cleaned["class_name"] == "Fighter"
    assert cleaned["template_id"] == se_active_template.pk
    assert cleaned["template_name"] == se_active_template.name
    assert cleaned["active_template_id"] == se_active_template.pk
    assert cleaned["min_level"] == 1
    assert cleaned["max_level"] == 5
    assert cleaned["coins_cp"] == 500
    assert kind.snapshot(se_club, cleaned) == {
        "name": "Fighter",
        "min_level": 1,
        "max_level": 5,
        "coins_cp": 500,
        "lines": [
            {
                "item_id": se_item_sword.pk,
                "quantity": 2,
                "choice_group": "",
                "choice_option": "",
                "coins_cp": 0,
            }
        ],
        "entry_id": entry.pk,
    }


def test_validate_new_entry_when_no_match(se_club, se_active_template, se_item_sword):
    kind = get(ENTRY)
    cleaned = kind.validate(se_club, _raw(se_item_sword, min_level=6, max_level=10))
    assert cleaned["entry_id"] is None
    assert kind.snapshot(se_club, cleaned) == {}


def test_validate_matches_by_entry_id_and_allows_range_change(
    se_club, se_active_template, se_class_fighter, se_item_sword
):
    entry = _make_entry(se_active_template, se_class_fighter, min_level=1, max_level=5)
    cleaned = get(ENTRY).validate(
        se_club, _raw(se_item_sword, entry_id=entry.pk, min_level=6, max_level=10)
    )
    assert cleaned["entry_id"] == entry.pk
    assert cleaned["min_level"] == 6
    assert cleaned["max_level"] == 10


def test_validate_entry_id_of_other_class_refused(
    se_club, se_active_template, se_class_fighter, se_item_sword
):
    entry = _make_entry(se_active_template, se_class_fighter)
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, entry_id=entry.pk, class_name="Wizard"))
    message = str(exc.value)
    assert "Fighter" in message
    assert "Wizard" in message


def test_validate_unknown_entry_id_refused(se_club, se_active_template, se_item_sword):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, entry_id=9999))
    assert "No class entry with id 9999" in str(exc.value)


@pytest.mark.parametrize(
    "min_level,max_level", [(0, 5), (1, 21), (21, 22), (5, 3), (True, 5), (1, "5"), (None, 5)]
)
def test_bad_level_range_refused(se_club, se_active_template, se_item_sword, min_level, max_level):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, min_level=min_level, max_level=max_level))
    assert "level" in str(exc.value).lower()


@pytest.mark.parametrize("coins_cp", [-1, True, "500", None])
def test_bad_coins_refused(se_club, se_active_template, se_item_sword, coins_cp):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, coins_cp=coins_cp))
    assert "coins_cp" in str(exc.value)


def test_zero_coins_allowed(se_club, se_active_template, se_item_sword):
    cleaned = get(ENTRY).validate(se_club, _raw(se_item_sword, coins_cp=0))
    assert cleaned["coins_cp"] == 0


def test_unknown_field_refused(se_club, se_active_template, se_item_sword):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, bogus=1))
    assert "Unknown fields: bogus" in str(exc.value)


def test_unknown_class_refused_with_plain_message(se_club, se_active_template, se_item_sword):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, class_name="Dragon Knight"))
    assert 'no active class "Dragon Knight"' in str(exc.value)


def test_inactive_class_refused(se_club, se_active_template, se_class_fighter, se_item_sword):
    se_class_fighter.is_active = False
    se_class_fighter.save()
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword))
    assert 'no active class "Fighter"' in str(exc.value)


@pytest.mark.parametrize(
    "lines,message",
    [
        ([], "At least one line"),
        ([{"item_id": 1, "quantity": 0}], "quantity"),
        ([{"item_id": 1, "quantity": 100}], "quantity"),
        ([{"item_id": 1, "quantity": True}], "quantity"),
        ([{"quantity": 1}], "item_id or item_ref"),
        ([{"item_id": 1, "item_ref": "$a", "quantity": 1}], "exactly one"),
        ([{"item_id": 424242, "quantity": 1}], "unknown item id"),
        ([{"item_id": "x", "quantity": 1}], "item_id must be an integer"),
    ],
)
def test_bad_lines_refused(se_club, se_active_template, se_item_sword, lines, message):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, lines=lines))
    assert message in str(exc.value)


def test_retired_item_line_refused(se_club, se_active_template, se_item_retired):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(
            se_club, _raw(None, lines=[{"item_id": se_item_retired.pk, "quantity": 1}])
        )
    assert "retired" in str(exc.value)


def test_choice_group_needs_two_lines(se_club, se_active_template, se_item_sword, se_item_armor):
    lines = [
        {"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "armor"},
    ]
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(None, lines=lines))
    assert "at least 2 lines" in str(exc.value)

    good = lines + [{"item_id": se_item_armor.pk, "quantity": 1, "choice_group": "armor"}]
    cleaned = get(ENTRY).validate(se_club, _raw(None, lines=good))
    assert cleaned["lines"][1]["choice_group"] == "armor"


# --- overlap ----------------------------------------------------------------


def test_overlap_refused_and_names_both_ranges(
    se_club, se_active_template, se_class_fighter, se_item_sword
):
    _make_entry(se_active_template, se_class_fighter, min_level=1, max_level=5)
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, min_level=3, max_level=8, coins_cp=100))
    message = str(exc.value)
    assert "Fighter levels 3-8" in message
    assert "Fighter levels 1-5" in message
    assert "overlaps" in message


def test_touching_ranges_do_not_overlap(
    se_club, se_active_template, se_class_fighter, se_item_sword
):
    _make_entry(se_active_template, se_class_fighter, min_level=1, max_level=5)
    cleaned = get(ENTRY).validate(se_club, _raw(se_item_sword, min_level=6, max_level=10))
    assert cleaned["entry_id"] is None


def test_overlap_only_with_same_class(
    se_club, se_active_template, se_class_fighter, se_class_wizard, se_item_sword
):
    _make_entry(se_active_template, se_class_fighter, min_level=1, max_level=5)
    cleaned = get(ENTRY).validate(
        se_club, _raw(se_item_sword, class_name="Wizard", min_level=3, max_level=8)
    )
    assert cleaned["entry_id"] is None


# --- template targeting ------------------------------------------------------


def test_blank_template_uses_active(
    se_club, se_active_template, se_inactive_template, se_item_sword
):
    cleaned = get(ENTRY).validate(se_club, _raw(se_item_sword, template=""))
    assert cleaned["template_id"] == se_active_template.pk
    assert cleaned["active_template_id"] == se_active_template.pk


def test_named_template_case_insensitive(
    se_club, se_active_template, se_inactive_template, se_item_sword
):
    cleaned = get(ENTRY).validate(se_club, _raw(se_item_sword, template="INACTIVE TEMPLATE"))
    assert cleaned["template_id"] == se_inactive_template.pk
    assert cleaned["template_name"] == se_inactive_template.name
    assert cleaned["active_template_id"] == se_active_template.pk


def test_unknown_template_lists_club_templates(
    se_club, se_active_template, se_inactive_template, se_item_sword
):
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, template="Nope"))
    message = str(exc.value)
    assert "Unknown starting equipment template" in message
    assert "Active Template" in message
    assert "Inactive Template" in message


def test_entry_id_with_blank_template_uses_entry_own_template(
    se_club, se_active_template, se_inactive_template, se_class_fighter, se_item_sword
):
    entry = _make_entry(se_inactive_template, se_class_fighter)
    cleaned = get(ENTRY).validate(se_club, _raw(se_item_sword, entry_id=entry.pk))
    assert cleaned["template_id"] == se_inactive_template.pk
    assert cleaned["entry_id"] == entry.pk


def test_named_template_differing_from_entry_template_refused(
    se_club, se_active_template, se_inactive_template, se_class_fighter, se_item_sword
):
    entry = _make_entry(se_active_template, se_class_fighter)
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(
            se_club, _raw(se_item_sword, entry_id=entry.pk, template="Inactive Template")
        )
    assert "No class entry with id" in str(exc.value)


def test_template_deleted_before_apply_refuses(
    se_club, se_connection, se_active_template, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword))
    se_active_template.delete()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "no longer exists" in str(exc.value)


# --- club scoping ------------------------------------------------------------


def test_other_club_template_name_refused(
    se_club, se_other_club, se_active_template, se_item_sword
):
    StartingEquipmentTemplate.objects.create(club=se_other_club, name="Other Only", is_active=True)
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, template="Other Only"))
    assert "Unknown starting equipment template" in str(exc.value)


def test_other_club_entry_id_refused(
    se_club, se_other_club, se_active_template, se_class_fighter, se_item_sword
):
    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other T", is_active=True
    )
    from character_options.models import CharacterClass

    other_fighter = CharacterClass.objects.get(club=se_other_club, name="Fighter")
    other_entry = _make_entry(other_template, other_fighter)
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(se_item_sword, entry_id=other_entry.pk))
    assert "No class entry with id" in str(exc.value)


def test_other_club_item_in_lines_refused(
    se_club, se_other_club, se_active_template, se_item_sword
):
    from items.models import Item

    other_item = Item.objects.create(club=se_other_club, name="Other Sword", value_cp=1)
    with pytest.raises(ChangeInvalid) as exc:
        get(ENTRY).validate(se_club, _raw(None, lines=[{"item_id": other_item.pk, "quantity": 1}]))
    assert "unknown item id" in str(exc.value)


def test_apply_leaves_other_club_entries_untouched(
    se_club,
    se_other_club,
    se_connection,
    se_active_template,
    se_class_fighter,
    se_item_sword,
    se_admin,
):
    from character_options.models import CharacterClass

    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other T", is_active=True
    )
    other_fighter = CharacterClass.objects.get(club=se_other_club, name="Fighter")
    other_entry = _make_entry(
        other_template, other_fighter, coins_cp=777, lines=[{"item_id": se_item_sword.pk}]
    )
    # Note: se_item_sword belongs to se_club; give the other club its own item.
    from items.models import Item

    other_item = Item.objects.create(club=se_other_club, name="Other Sword", value_cp=1)
    other_entry.lines.all().delete()
    StartingEquipmentClassLine.objects.create(class_entry=other_entry, item_id=other_item.pk)

    change = _propose(se_connection, _raw(se_item_sword, coins_cp=123))
    changes_service.approve(change, se_admin)

    other_entry.refresh_from_db()
    assert other_entry.coins_cp == 777
    assert _entry_lines(other_entry) == [
        {"item_id": other_item.pk, "quantity": 1, "choice_group": ""}
    ]


# --- apply / undo ------------------------------------------------------------


def test_apply_creates_new_entry(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword, min_level=6, max_level=10, coins_cp=250))
    assert change.before == {}
    change = changes_service.approve(change, se_admin)
    entry = StartingEquipmentClassEntry.objects.get(
        template=se_active_template, class_option=se_class_fighter, min_level=6, max_level=10
    )
    assert entry.coins_cp == 250
    assert _entry_lines(entry) == [{"item_id": se_item_sword.pk, "quantity": 1, "choice_group": ""}]
    assert change.status == ProposedChange.Status.APPROVED
    assert change.applied["entry_id"] == entry.pk
    assert change.applied["created"] is True
    assert change.target == entry


def test_apply_replaces_whole_entry(
    se_club,
    se_connection,
    se_active_template,
    se_class_fighter,
    se_item_sword,
    se_item_armor,
    se_admin,
):
    entry = _make_entry(
        se_active_template,
        se_class_fighter,
        min_level=1,
        max_level=5,
        coins_cp=100,
        lines=[{"item_id": se_item_sword.pk, "quantity": 1}],
    )
    change = _propose(
        se_connection,
        _raw(
            se_item_armor,
            entry_id=entry.pk,
            min_level=1,
            max_level=10,
            coins_cp=900,
            lines=[{"item_id": se_item_armor.pk, "quantity": 1}],
        ),
    )
    assert change.before["entry_id"] == entry.pk
    change = changes_service.approve(change, se_admin)
    entry.refresh_from_db()
    assert entry.max_level == 10
    assert entry.coins_cp == 900
    assert _entry_lines(entry) == [{"item_id": se_item_armor.pk, "quantity": 1, "choice_group": ""}]
    assert change.applied["entry_id"] == entry.pk
    assert change.applied["created"] is False


def test_apply_refuses_when_entry_changed_since_proposal(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    entry = _make_entry(se_active_template, se_class_fighter)
    change = _propose(se_connection, _raw(se_item_sword, coins_cp=999))
    entry.coins_cp = 42
    entry.save()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_apply_refuses_when_entry_deleted_since_proposal(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    entry = _make_entry(se_active_template, se_class_fighter)
    change = _propose(se_connection, _raw(se_item_sword))
    entry.delete()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "removed since it was proposed" in str(exc.value)


def test_apply_refuses_new_entry_when_one_now_exists(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword, min_level=6, max_level=10))
    _make_entry(se_active_template, se_class_fighter, min_level=6, max_level=10)
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "already exists" in str(exc.value)


def test_apply_refuses_new_overlap_appearing(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword, min_level=6, max_level=10))
    _make_entry(se_active_template, se_class_fighter, min_level=8, max_level=12)
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    message = str(exc.value)
    assert "levels 6-10" in message
    assert "levels 8-12" in message


def test_apply_refuses_retired_item_line(
    se_club, se_connection, se_active_template, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword, min_level=6, max_level=10))
    se_item_sword.retired = True
    se_item_sword.save()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "retired" in str(exc.value)


def test_undo_create_removes_entry(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword, min_level=6, max_level=10))
    change = changes_service.approve(change, se_admin)
    assert StartingEquipmentClassEntry.objects.filter(min_level=6, max_level=10).exists()
    change = changes_service.undo(change, se_admin)
    assert not StartingEquipmentClassEntry.objects.filter(min_level=6, max_level=10).exists()
    assert change.status == ProposedChange.Status.REVERSED


def test_undo_replace_restores_entry(
    se_club,
    se_connection,
    se_active_template,
    se_class_fighter,
    se_item_sword,
    se_item_armor,
    se_admin,
):
    entry = _make_entry(
        se_active_template,
        se_class_fighter,
        min_level=1,
        max_level=5,
        coins_cp=100,
        lines=[{"item_id": se_item_sword.pk, "quantity": 2}],
    )
    change = _propose(
        se_connection,
        _raw(
            se_item_armor,
            entry_id=entry.pk,
            max_level=10,
            coins_cp=900,
            lines=[{"item_id": se_item_armor.pk, "quantity": 1}],
        ),
    )
    changes_service.approve(change, se_admin)
    changes_service.undo(change, se_admin)
    entry.refresh_from_db()
    assert entry.max_level == 5
    assert entry.coins_cp == 100
    assert _entry_lines(entry) == [{"item_id": se_item_sword.pk, "quantity": 2, "choice_group": ""}]


def test_undo_refuses_after_later_edit(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    entry = _make_entry(se_active_template, se_class_fighter)
    change = _propose(se_connection, _raw(se_item_sword, coins_cp=999))
    changes_service.approve(change, se_admin)
    entry.coins_cp = 42
    entry.save()
    with pytest.raises(ChangeNotUndoable) as exc:
        changes_service.undo(change, se_admin)
    assert "changed since approval" in str(exc.value)


# --- admin edit (A23) ---------------------------------------------------------


def test_admin_edit_revalidates_and_applies(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    _make_entry(se_active_template, se_class_fighter, coins_cp=100)
    change = _propose(se_connection, _raw(se_item_sword, coins_cp=500))
    edited = dict(change.payload)
    edited["coins_cp"] = 1234
    change = changes_service.edit(change, se_admin, edited)
    assert change.edited_payload["coins_cp"] == 1234
    assert change.edited_payload["template_id"] == se_active_template.pk
    assert change.edited_payload["active_template_id"] == se_active_template.pk
    change = changes_service.approve(change, se_admin)
    entry = StartingEquipmentClassEntry.objects.get(template=se_active_template)
    assert entry.coins_cp == 1234


def test_admin_edit_bad_edit_refused(
    se_club, se_connection, se_active_template, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword))
    edited = dict(change.payload)
    edited["coins_cp"] = -5
    with pytest.raises(ChangeInvalid):
        changes_service.edit(change, se_admin, edited)
    change.refresh_from_db()
    assert change.edited_payload is None


def test_admin_edit_equal_to_original_clears_edited_payload(
    se_club, se_connection, se_active_template, se_item_sword, se_admin
):
    change = _propose(se_connection, _raw(se_item_sword))
    edited = dict(change.payload)
    edited["coins_cp"] = 500
    change = changes_service.edit(change, se_admin, edited)
    assert change.edited_payload is None


# --- diff / preview / summary --------------------------------------------------


def test_diff_rows_before_after(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_item_armor
):
    _make_entry(
        se_active_template,
        se_class_fighter,
        coins_cp=100,
        lines=[{"item_id": se_item_sword.pk, "quantity": 1}],
    )
    change = _propose(
        se_connection,
        _raw(
            se_item_armor,
            coins_cp=500,
            lines=[
                {"item_id": se_item_armor.pk, "quantity": 1},
                {"item_id": se_item_sword.pk, "quantity": 2, "choice_group": "weapon"},
                {"item_id": se_item_armor.pk, "quantity": 1, "choice_group": "weapon"},
            ],
        ),
    )
    rows = {row.label: row for row in get(ENTRY).diff(change)}
    assert rows["Class"].before == "Fighter"
    assert rows["Class"].after == "Fighter"
    assert rows["Levels"].before == "1-5"
    assert rows["Levels"].after == "1-5"
    assert rows["Base coins"].before == "100 cp (1 gp)"
    assert rows["Base coins"].after == "500 cp (5 gp)"
    assert "1× Longsword" in rows["Lines"].before
    assert 'choice "weapon": 2× Longsword' in rows["Lines"].after


def test_diff_new_entry_shows_dash_before(
    se_club, se_connection, se_active_template, se_item_sword
):
    change = _propose(se_connection, _raw(se_item_sword, min_level=6, max_level=10))
    rows = {row.label: row for row in get(ENTRY).diff(change)}
    assert rows["Class"].before == "—"
    assert rows["Levels"].before == "—"
    assert rows["Base coins"].before == "—"
    assert rows["Lines"].before == "—"
    assert rows["Class"].after == "Fighter"


def test_preview_blocks_and_not_active_notice(
    se_club,
    se_connection,
    se_active_template,
    se_inactive_template,
    se_class_fighter,
    se_item_sword,
):
    _make_entry(
        se_inactive_template,
        se_class_fighter,
        coins_cp=100,
        lines=[{"item_id": se_item_sword.pk, "quantity": 1}],
    )
    change = _propose(
        se_connection,
        _raw(se_item_sword, template="Inactive Template", coins_cp=500),
    )
    template_name, ctx = preview_for(change)
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert ctx["not_active"] is True
    assert ctx["active_changed"] is False
    assert ctx["before_blocks"][0]["heading"] == "Fighter"
    assert ctx["before_blocks"][0]["lines"][0]["item"].name == "Longsword"
    assert ctx["after_blocks"][0]["lines"][0]["quantity"] == 1
    assert ctx["after_blocks"][0]["coins_text"] == "500 cp (5 gp)"


def test_preview_active_changed_notice(
    se_club, se_connection, se_active_template, se_inactive_template, se_item_sword
):
    change = _propose(se_connection, _raw(se_item_sword))
    se_active_template.is_active = False
    se_active_template.save()
    se_inactive_template.is_active = True
    se_inactive_template.save()
    _ctx = preview_for(change)[1]
    assert _ctx["not_active"] is True
    assert _ctx["active_changed"] is True


def test_preview_tolerates_bare_payload(club):
    """The shared stub test posts a payload with only template keys."""
    change = ProposedChange(
        club=club,
        kind=ENTRY,
        payload={"template_id": 999, "template_name": "Test Template", "active_template_id": 1},
    )
    template_name, ctx = preview_for(change)
    assert template_name == "agent_access/changes/preview/starting_equipment.html"
    assert ctx["before_blocks"] == []
    assert ctx["after_blocks"] == []


def test_summary_new_and_replace(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_item_armor
):
    change = _propose(se_connection, _raw(se_item_sword, min_level=6, max_level=10))
    assert (
        entry_kind_module.summary(change)
        == 'Starting class entry: Fighter levels 6-10 in "Active Template" (new)'
    )
    _make_entry(
        se_active_template,
        se_class_fighter,
        lines=[{"item_id": se_item_sword.pk}, {"item_id": se_item_armor.pk}],
    )
    change = _propose(
        se_connection,
        _raw(se_item_sword, lines=[{"item_id": se_item_sword.pk, "quantity": 1}]),
    )
    assert (
        entry_kind_module.summary(change)
        == 'Starting class entry: Fighter levels 1-5 in "Active Template" (replaces 2 lines with 1)'
    )


def test_review_page_renders_before_after_and_notices(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin, login
):
    _make_entry(
        se_active_template,
        se_class_fighter,
        coins_cp=100,
        lines=[{"item_id": se_item_sword.pk, "quantity": 1}],
    )
    change = _propose(se_connection, _raw(se_item_sword, coins_cp=500))
    client = login(se_admin)
    response = client.get(reverse("agent_access:change_detail", args=[se_club.slug, change.pk]))
    assert response.status_code == 200
    html = response.content.decode()
    assert "1× Longsword" in html
    assert "500 cp" in html
    assert "future claims only" in html


# --- remove kind (A44) ----------------------------------------------------------


def test_remove_validate_recomputes_display_keys(
    se_club, se_active_template, se_class_fighter, se_item_sword
):
    entry = _make_entry(
        se_active_template,
        se_class_fighter,
        min_level=1,
        max_level=5,
        coins_cp=500,
        lines=[{"item_id": se_item_sword.pk, "quantity": 2}],
    )
    kind = get(REMOVE)
    cleaned = kind.validate(se_club, {"entry_id": entry.pk})
    assert cleaned == {
        "entry_id": entry.pk,
        "class_name": "Fighter",
        "min_level": 1,
        "max_level": 5,
        "template_id": se_active_template.pk,
        "template_name": se_active_template.name,
        "active_template_id": None,
    }
    snap = kind.snapshot(se_club, cleaned)
    assert snap["entry_id"] == entry.pk
    assert snap["name"] == "Fighter"
    assert snap["lines"] == [
        {
            "item_id": se_item_sword.pk,
            "quantity": 2,
            "choice_group": "",
            "choice_option": "",
            "coins_cp": 0,
        }
    ]


def test_remove_validate_unknown_id_refused(se_club, se_active_template):
    with pytest.raises(ChangeInvalid) as exc:
        get(REMOVE).validate(se_club, {"entry_id": 9999})
    assert "No class entry with id 9999 in this club" in str(exc.value)


def test_remove_validate_other_club_id_refused(
    se_club, se_other_club, se_active_template, se_class_fighter
):
    other_template = StartingEquipmentTemplate.objects.create(
        club=se_other_club, name="Other T", is_active=True
    )
    from character_options.models import CharacterClass

    other_fighter = CharacterClass.objects.get(club=se_other_club, name="Fighter")
    other_entry = _make_entry(other_template, other_fighter)
    with pytest.raises(ChangeInvalid) as exc:
        get(REMOVE).validate(se_club, {"entry_id": other_entry.pk})
    assert "No class entry with id" in str(exc.value)


def test_remove_validate_unknown_field_refused(se_club, se_active_template, se_class_fighter):
    entry = _make_entry(se_active_template, se_class_fighter)
    with pytest.raises(ChangeInvalid) as exc:
        get(REMOVE).validate(se_club, {"entry_id": entry.pk, "bogus": 1})
    assert "Unknown fields: bogus" in str(exc.value)


def test_remove_apply_deletes_entry_and_undo_restores(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    entry = _make_entry(
        se_active_template,
        se_class_fighter,
        min_level=3,
        max_level=8,
        coins_cp=750,
        lines=[{"item_id": se_item_sword.pk, "quantity": 2}],
    )
    change = _propose(se_connection, {"entry_id": entry.pk}, kind=REMOVE)
    assert change.before["entry_id"] == entry.pk
    assert change.before["name"] == "Fighter"
    change = changes_service.approve(change, se_admin)
    assert not StartingEquipmentClassEntry.objects.filter(pk=entry.pk).exists()
    assert change.applied["removed"] is True
    assert change.target == se_active_template

    change = changes_service.undo(change, se_admin)
    restored = StartingEquipmentClassEntry.objects.get(template=se_active_template)
    assert restored.class_option == se_class_fighter
    assert restored.min_level == 3
    assert restored.max_level == 8
    assert restored.coins_cp == 750
    assert _entry_lines(restored) == [
        {"item_id": se_item_sword.pk, "quantity": 2, "choice_group": ""}
    ]
    assert change.status == ProposedChange.Status.REVERSED


def test_remove_apply_stale_refused(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    entry = _make_entry(se_active_template, se_class_fighter)
    change = _propose(se_connection, {"entry_id": entry.pk}, kind=REMOVE)
    entry.coins_cp = 1
    entry.save()
    with pytest.raises(ChangeInvalid) as exc:
        changes_service.approve(change, se_admin)
    assert "changed since it was proposed" in str(exc.value)


def test_remove_undo_refused_when_range_reoccupied(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword, se_admin
):
    entry = _make_entry(se_active_template, se_class_fighter, min_level=1, max_level=5)
    change = _propose(se_connection, {"entry_id": entry.pk}, kind=REMOVE)
    changes_service.approve(change, se_admin)
    _make_entry(se_active_template, se_class_fighter, min_level=4, max_level=9)
    with pytest.raises(ChangeNotUndoable) as exc:
        changes_service.undo(change, se_admin)
    assert "overlaps" in str(exc.value)


def test_remove_diff_preview_summary(
    se_club, se_connection, se_active_template, se_class_fighter, se_item_sword
):
    entry = _make_entry(
        se_active_template,
        se_class_fighter,
        coins_cp=500,
        lines=[{"item_id": se_item_sword.pk, "quantity": 1}],
    )
    change = _propose(se_connection, {"entry_id": entry.pk}, kind=REMOVE)

    rows = {row.label: row for row in get(REMOVE).diff(change)}
    assert rows["Class"].before == "Fighter"
    assert rows["Class"].after == "Removed"
    assert rows["Levels"].before == "1-5"
    assert rows["Base coins"].before == "500 cp (5 gp)"
    assert "1× Longsword" in rows["Lines"].before

    _template, ctx = preview_for(change)
    assert ctx["before_blocks"][0]["heading"] == "Fighter"
    assert ctx["after_blocks"] == []

    assert (
        remove_kind_module.summary(change)
        == 'Remove starting class entry: Fighter levels 1-5 from "Active Template"'
    )
