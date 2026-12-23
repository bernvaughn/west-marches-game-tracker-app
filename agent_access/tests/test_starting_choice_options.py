"""Choice options and line coins in the MCP starting equipment tools (U881)."""

import pytest

from agent_access.change_kinds import get
from agent_access.change_kinds.base import ChangeInvalid
from agent_access.change_kinds.bundle import _same_starting_payload
from agent_access.change_kinds.starting_common import (
    CLASS_SPEC,
    entries_equal,
    entry_snapshot,
    validate_lines,
)
from agent_access.models import ProposedChange
from agent_access.tokens import create_token
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U881")]


def _lines(sword, armor):
    return [
        {"item_id": sword.pk, "quantity": 1, "choice_group": "kit", "choice_option": "A"},
        {
            "item_id": armor.pk,
            "quantity": 1,
            "choice_group": "kit",
            "choice_option": "A",
            "coins_cp": 400,
        },
        {"item_id": sword.pk, "quantity": 1, "choice_group": "kit", "choice_option": "B"},
    ]


def test_validate_keeps_option_and_coins_and_allows_item_in_two_options(
    se_club, se_item_sword, se_item_armor
):
    cleaned = validate_lines(se_club, _lines(se_item_sword, se_item_armor))
    assert cleaned[0]["choice_option"] == "A"
    assert "coins_cp" not in cleaned[0]
    assert cleaned[1]["coins_cp"] == 400
    assert cleaned[2]["choice_option"] == "B"


@pytest.mark.parametrize(
    ("extra", "text"),
    [
        ({"choice_group": "", "choice_option": "A"}, "needs a choice_group"),
        ({"choice_group": "g", "choice_option": 5}, "must be a string"),
        ({"choice_group": "g", "choice_option": "x" * 51}, "at most 50"),
        ({"coins_cp": -1}, "between 0"),
        ({"coins_cp": True}, "must be an integer"),
        ({"coins_cp": "5"}, "must be an integer"),
    ],
)
def test_validate_refuses_bad_option_or_coins(se_club, se_item_sword, extra, text):
    line = {"item_id": se_item_sword.pk, "quantity": 1, **extra}
    with pytest.raises(ChangeInvalid, match=text):
        validate_lines(se_club, [line])


def test_validate_refuses_same_item_twice_in_one_option(se_club, se_item_sword, se_item_armor):
    lines = _lines(se_item_sword, se_item_armor)
    lines.append(dict(lines[0]))
    with pytest.raises(ChangeInvalid, match="appears twice in option 'A'"):
        validate_lines(se_club, lines)


def test_validate_group_needs_two_options(se_club, se_item_sword, se_item_armor):
    lines = [
        {"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "g", "choice_option": "A"},
        {"item_id": se_item_armor.pk, "quantity": 1, "choice_group": "g", "choice_option": "A"},
    ]
    with pytest.raises(ChangeInvalid, match="at least 2 options"):
        validate_lines(se_club, lines)


def test_old_payload_cleans_as_before(se_club, se_item_sword, se_item_armor):
    lines = [
        {"item_id": se_item_sword.pk, "quantity": 1, "choice_group": "g"},
        {"item_id": se_item_armor.pk, "quantity": 2, "choice_group": "g"},
        {"item_id": se_item_sword.pk, "quantity": 1},
    ]
    assert validate_lines(se_club, lines) == lines
    with pytest.raises(ChangeInvalid, match="appears twice in choice group"):
        validate_lines(se_club, [lines[0], dict(lines[0])])


def test_entries_equal_treats_missing_keys_as_defaults():
    old = {"name": "x", "lines": [{"item_id": 1, "quantity": 1, "choice_group": ""}]}
    new = {
        "name": "x",
        "lines": [
            {"item_id": 1, "quantity": 1, "choice_group": "", "choice_option": "", "coins_cp": 0}
        ],
    }
    assert entries_equal(old, new)


def _change(club, connection, kind, payload, before):
    return ProposedChange(
        club=club,
        connection=connection,
        kind=kind,
        payload=payload,
        before=before,
        status="pending",
    )


@pytest.fixture
def se_secret(se_club, se_connection):
    _, secret = create_token(se_connection.user, se_club, "SE MCP")
    return secret


def test_class_apply_and_undo_round_trip(
    se_club,
    se_active_template,
    se_class_fighter,
    se_item_sword,
    se_item_armor,
    se_connection,
    se_secret,
    call,
):
    existing = StartingEquipmentClassEntry.objects.create(
        template=se_active_template,
        class_option=se_class_fighter,
        min_level=1,
        max_level=5,
        coins_cp=0,
    )
    StartingEquipmentClassLine.objects.create(
        class_entry=existing, item=se_item_sword, quantity=3, choice_option="", coins_cp=7
    )
    kind = get("starting_class_entry")
    raw = {
        "template": se_active_template.name,
        "class_name": "Fighter",
        "min_level": 1,
        "max_level": 5,
        "coins_cp": 0,
        "lines": _lines(se_item_sword, se_item_armor),
    }
    cleaned = kind.validate(se_club, raw)
    before = kind.snapshot(se_club, cleaned)
    change = _change(se_club, se_connection, "starting_class_entry", cleaned, before)
    entry = kind.apply(change, None)
    snap = entry_snapshot(entry, CLASS_SPEC)
    assert [(ln["choice_option"], ln["coins_cp"]) for ln in snap["lines"]] == [
        ("A", 0),
        ("A", 400),
        ("B", 0),
    ]

    is_error, result = call(se_secret, "list_starting_equipment")
    assert not is_error
    assert "choice_option" in str(result)
    assert "coins_cp" in str(result)

    change.status = "approved"
    kind.undo(change, None)
    lines = list(StartingEquipmentClassEntry.objects.get(pk=existing.pk).lines.all())
    assert [(ln.quantity, ln.coins_cp, ln.choice_option) for ln in lines] == [(3, 7, "")]


def test_background_apply_keeps_option_and_coins(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_item_armor, se_connection
):
    kind = get("starting_background_entry")
    raw = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 0,
        "lines": _lines(se_item_sword, se_item_armor),
    }
    cleaned = kind.validate(se_club, raw)
    change = _change(
        se_club,
        se_connection,
        "starting_background_entry",
        cleaned,
        kind.snapshot(se_club, cleaned),
    )
    entry = kind.apply(change, None)
    lines = list(entry.lines.order_by("id"))
    assert [ln.choice_option for ln in lines] == ["A", "A", "B"]
    assert [ln.coins_cp for ln in lines] == [0, 400, 0]
    assert StartingEquipmentBackgroundEntry.objects.filter(pk=entry.pk).exists()


def _strip_new_keys(snap):
    snap = dict(snap)
    snap["lines"] = [
        {k: v for k, v in ln.items() if k not in ("choice_option", "coins_cp")}
        for ln in snap.get("lines", [])
    ]
    return snap


def test_background_apply_and_undo_restore_old_lines(
    se_club, se_active_template, se_bg_acolyte, se_item_sword, se_item_armor, se_connection
):
    existing = StartingEquipmentBackgroundEntry.objects.create(
        template=se_active_template, background_option=se_bg_acolyte, coins_cp=5
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=existing, item=se_item_armor, quantity=2, coins_cp=9
    )
    kind = get("starting_background_entry")
    raw = {
        "template": se_active_template.name,
        "background": se_bg_acolyte.name,
        "coins_cp": 5,
        "lines": _lines(se_item_sword, se_item_armor),
    }
    cleaned = kind.validate(se_club, raw)
    change = _change(
        se_club,
        se_connection,
        "starting_background_entry",
        cleaned,
        kind.snapshot(se_club, cleaned),
    )
    kind.apply(change, None)
    assert existing.lines.count() == 3
    change.status = "approved"
    kind.undo(change, None)
    lines = list(existing.lines.all())
    assert [(ln.item_id, ln.quantity, ln.coins_cp, ln.choice_option) for ln in lines] == [
        (se_item_armor.pk, 2, 9, "")
    ]


@pytest.mark.parametrize("which", ["class", "background"])
def test_old_snapshots_without_new_keys_still_apply_and_undo(
    which,
    se_club,
    se_active_template,
    se_class_fighter,
    se_bg_acolyte,
    se_item_sword,
    se_item_armor,
    se_connection,
):
    if which == "class":
        kind_name = "starting_class_entry"
        existing = StartingEquipmentClassEntry.objects.create(
            template=se_active_template,
            class_option=se_class_fighter,
            min_level=1,
            max_level=5,
            coins_cp=0,
        )
        StartingEquipmentClassLine.objects.create(
            class_entry=existing, item=se_item_sword, quantity=3
        )
        raw = {"class_name": "Fighter", "min_level": 1, "max_level": 5}
    else:
        kind_name = "starting_background_entry"
        existing = StartingEquipmentBackgroundEntry.objects.create(
            template=se_active_template, background_option=se_bg_acolyte, coins_cp=0
        )
        StartingEquipmentBackgroundLine.objects.create(
            background_entry=existing, item=se_item_sword, quantity=3
        )
        raw = {"background": se_bg_acolyte.name}
    kind = get(kind_name)
    raw.update(
        template=se_active_template.name,
        coins_cp=0,
        lines=[{"item_id": se_item_armor.pk, "quantity": 1}],
    )
    cleaned = kind.validate(se_club, raw)
    before = _strip_new_keys(kind.snapshot(se_club, cleaned))
    change = _change(se_club, se_connection, kind_name, cleaned, before)
    kind.apply(change, None)
    change.applied = _strip_new_keys(change.applied)
    assert [ln.item_id for ln in existing.lines.all()] == [se_item_armor.pk]
    change.status = "approved"
    kind.undo(change, None)
    lines = list(existing.lines.all())
    assert [(ln.item_id, ln.quantity, ln.coins_cp) for ln in lines] == [(se_item_sword.pk, 3, 0)]


@pytest.mark.parametrize("extra", [{"coins_cp": 0}, {"choice_option": ""}, {"choice_option": None}])
@pytest.mark.parametrize("kind", ["starting_class_entry", "starting_background_entry"])
def test_bundle_retry_with_blank_option_or_zero_coins_is_not_a_change(kind, extra):
    stored = {
        "template_id": 1,
        "template_name": "T",
        "active_template_id": 1,
        "coins_cp": 0,
        "lines": [{"item_id": 5, "quantity": 1}],
    }
    if kind == "starting_class_entry":
        stored.update(class_name="Fighter", min_level=1, max_level=5, entry_id=None)
    else:
        stored.update(background="Acolyte")
    raw = {k: v for k, v in stored.items() if k not in ("template_id", "active_template_id")}
    raw["template"] = "T"
    raw["lines"] = [{"item_id": 5, "quantity": 1, **extra}]
    assert _same_starting_payload(kind, raw, stored)
    raw["lines"][0]["coins_cp"] = 3
    assert not _same_starting_payload(kind, raw, stored)
