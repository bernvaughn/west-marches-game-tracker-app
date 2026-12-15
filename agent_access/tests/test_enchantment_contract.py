"""Contract tests for the enchantment MCP kinds (A54 to A57).

Covers the shared rules in ``change_kinds/enchantment.py``, the four stub kinds
and tools, and the bundle wiring (flat keys, family map, ref specs).
"""

import pytest

from agent_access import change_kinds
from agent_access.change_kinds import ChangeInvalid, ChangeKind
from agent_access.change_kinds import get as get_kind
from agent_access.change_kinds.bundle import FLAT_KEYS, REF_SPECS, flat_to_children
from agent_access.change_kinds.bundle import propose_bundle as propose_bundle_svc
from agent_access.change_kinds.enchantment import (
    ENCHANTMENT_FIELDS,
    enchanting_error_to_invalid,
    enchantment_diff_rows,
    enchantment_state,
    name_pattern_taken,
    resolve_tag_names,
    serialize_enchantment,
    tags_for_names,
    validate_enchantment_fields,
)
from agent_access.models import ProposedChange
from agent_access.services.changes import approve
from items import enchanting
from items.models import Enchantment, Item, ItemTag

pytestmark = [pytest.mark.django_db]

STUB_KINDS = [
    "enchantment_create",
    "enchantment_update",
    "enchantment_retire",
    "enchanted_item_create",
]


@pytest.fixture
def tags(club):
    return {
        name: ItemTag.objects.create(club=club, name=name) for name in ("Weapon", "Armor", "Magic")
    }


def _good(**extra):
    return {"name_pattern": "{base} +1", "flat_cp": 1000, "rarity": "uncommon", **extra}


# --- Field validation ---


@pytest.mark.story("A54")
def test_full_payload_is_cleaned(club, tags):
    cleaned = validate_enchantment_fields(
        club,
        {
            "name_pattern": "  {base} of Fire ",
            "flat_cp": 250,
            "rarity": "rare",
            "description": "Burns.",
            "traits": "fire,  magic",
            "gm_details": "Secret.",
            "tags_added": ["weapon"],
            "tags_removed": [],
            "require_all": ["Weapon"],
            "require_any": ["armor", "magic"],
            "require_none": [],
            "no_starting_equipment": True,
            "cannot_be_removed": False,
            "choice_label": "Element",
            "choices": ["Fire ", "Cold"],
        },
    )
    assert set(cleaned) == set(ENCHANTMENT_FIELDS)
    assert cleaned["name_pattern"] == "{base} of Fire"
    assert cleaned["traits"] == "fire, magic"
    assert cleaned["tags_added"] == ["Weapon"]
    assert cleaned["require_any"] == ["Armor", "Magic"]
    assert cleaned["choices"] == ["Fire", "Cold"]


@pytest.mark.story("A54")
def test_minimal_payload_gets_defaults(club):
    cleaned = validate_enchantment_fields(club, {"name_pattern": "{base} +1"})
    assert cleaned["flat_cp"] == 0
    assert cleaned["rarity"] == ""
    assert cleaned["choices"] == []
    assert cleaned["tags_added"] == []


@pytest.mark.story("A54")
@pytest.mark.parametrize(
    "raw,message",
    [
        ({}, "name_pattern is required"),
        ({"name_pattern": "Plain sword"}, "exactly once"),
        ({"name_pattern": "{base} {base}"}, "exactly once"),
        ({"name_pattern": 5}, "must be a string"),
        (_good(flat_cp=-1), "copper"),
        (_good(flat_cp=True), "copper"),
        (_good(flat_cp="100"), "copper"),
        (_good(flat_cp=2**31), "copper"),
        (_good(rarity="mythic"), "common"),
        (_good(rarity="trivial"), "one of"),
        (_good(no_starting_equipment="yes"), "true or false"),
        (_good(choices=["Fire"]), "choice label"),
        (_good(choices=["Fire", "fire"], choice_label="Type"), "unique"),
        (_good(choices=["Fire", " "], choice_label="Type"), "non-blank"),
        (_good(description=5), "must be a string"),
        (_good(choice_label="x" * 101), "at most 100"),
    ],
)
def test_bad_fields_are_refused(club, raw, message):
    with pytest.raises(ChangeInvalid) as exc:
        validate_enchantment_fields(club, raw)
    assert message.lower() in str(exc.value).lower()


@pytest.mark.story("A54")
def test_partial_checks_only_given_keys(club):
    assert validate_enchantment_fields(club, {"flat_cp": 5}, partial=True) == {"flat_cp": 5}
    assert validate_enchantment_fields(club, {}, partial=True) == {}
    with pytest.raises(ChangeInvalid):
        validate_enchantment_fields(club, {"flat_cp": -5}, partial=True)
    # choices alone is not cross-checked in partial mode; the kind checks the merged state
    assert validate_enchantment_fields(club, {"choices": ["A"]}, partial=True) == {"choices": ["A"]}
    with pytest.raises(ChangeInvalid):
        validate_enchantment_fields(club, {"choices": ["A"], "choice_label": ""}, partial=True)


# --- Tag resolver ---


@pytest.mark.story("A54")
def test_tags_match_ignoring_case_and_return_canonical_names(club, tags):
    assert resolve_tag_names(club, [" weapon", "ARMOR"], "tags_added") == ["Weapon", "Armor"]
    assert [t.pk for t in tags_for_names(club, ["weapon"])] == [tags["Weapon"].pk]


@pytest.mark.story("A54")
def test_unknown_tag_message(club, tags):
    with pytest.raises(ChangeInvalid) as exc:
        resolve_tag_names(club, ["Cursed"], "tags_added")
    assert 'Unknown tag "Cursed". Ask a club admin to add it.' in str(exc.value)


@pytest.mark.story("A54")
def test_retired_tag_is_unknown(club, tags):
    ItemTag.objects.filter(pk=tags["Magic"].pk).update(retired=True)
    with pytest.raises(ChangeInvalid, match="Unknown tag"):
        resolve_tag_names(club, ["Magic"], "require_all")


@pytest.mark.story("A54")
def test_other_clubs_tag_is_unknown(club, other_club, tags):
    ItemTag.objects.create(club=other_club, name="Foreign")
    with pytest.raises(ChangeInvalid, match="Unknown tag"):
        resolve_tag_names(club, ["Foreign"], "require_all")


@pytest.mark.story("A54")
def test_duplicate_tags_are_refused(club, tags):
    with pytest.raises(ChangeInvalid, match="twice"):
        resolve_tag_names(club, ["Weapon", "weapon"], "tags_added")


@pytest.mark.story("A54")
def test_tag_list_must_be_list_of_strings(club, tags):
    with pytest.raises(ChangeInvalid):
        resolve_tag_names(club, "Weapon", "tags_added")
    with pytest.raises(ChangeInvalid):
        resolve_tag_names(club, [1], "tags_added")


# --- State, diff, serializer ---


@pytest.fixture
def enchantment(club, tags):
    ench = Enchantment.objects.create(
        club=club, name_pattern="{base} +1", flat_cp=1250, rarity="rare", gm_details="Hidden"
    )
    ench.tags_added.add(tags["Weapon"], tags["Armor"])
    return ench


@pytest.mark.story("A54")
def test_state_has_sorted_tag_names(enchantment):
    state = enchantment_state(enchantment)
    assert state["tags_added"] == ["Armor", "Weapon"]
    assert state["id"] == enchantment.pk
    assert state["retired"] is False
    assert set(ENCHANTMENT_FIELDS) <= set(state)


@pytest.mark.story("A54")
def test_diff_rows_show_changes_in_plain_words(enchantment):
    before = enchantment_state(enchantment)
    after = dict(before, flat_cp=2000, tags_added=["Armor"])
    rows = {row.label: row for row in enchantment_diff_rows(before, after)}
    assert rows["Flat price"].before == "12 gp 5 sp"
    assert rows["Flat price"].after == "20 gp"
    assert rows["Tags added"].before == "Armor, Weapon"
    assert rows["Tags added"].after == "Armor"
    assert rows["Description"].before == "—"
    assert len(rows) == len(ENCHANTMENT_FIELDS)


@pytest.mark.story("A54")
def test_serialize_masks_gm_details(enchantment):
    assert serialize_enchantment(enchantment, True)["gm_details"] == "Hidden"
    masked = serialize_enchantment(enchantment, False)
    assert "gm_details" not in masked
    assert masked["flat_formatted"] == "12 gp 5 sp"


@pytest.mark.story("A54")
def test_name_pattern_taken_ignores_case_and_includes_retired(club, enchantment):
    assert name_pattern_taken(club, "{BASE} +1")
    assert not name_pattern_taken(club, "{base} +1", exclude_id=enchantment.pk)
    Enchantment.objects.filter(pk=enchantment.pk).update(retired=True)
    assert name_pattern_taken(club, "{base} +1")
    assert not name_pattern_taken(club, "{base} +2")


# --- Error mapping ---


@pytest.mark.story("A54")
@pytest.mark.parametrize(
    "exc",
    [
        enchanting.NotEligible(["Needs the Weapon tag."]),
        enchanting.NameClash("Name taken."),
        enchanting.ChoiceRequired("Pick a choice."),
        enchanting.InvalidChoice("Bad choice."),
        enchanting.Retired("Retired."),
        enchanting.GeneratedItemLocked("Locked."),
    ],
)
def test_enchanting_errors_map_to_change_invalid(exc):
    mapped = enchanting_error_to_invalid(exc)
    assert isinstance(mapped, ChangeInvalid)
    assert str(mapped) == str(exc)


# --- Stubs ---


@pytest.mark.story("A54")
@pytest.mark.parametrize("key", STUB_KINDS)
def test_stub_kind_is_registered_and_refuses(club, key):
    kind = get_kind(key)
    assert kind.feature is None
    assert not kind.club_admin_only
    with pytest.raises(ChangeInvalid, match="not built yet"):
        kind.validate(club, {})


@pytest.mark.story("A54")
@pytest.mark.parametrize(
    "tool_name,kwargs",
    [
        ("propose_enchantment", {"name_pattern": "{base} +1"}),
        ("propose_enchantment_update", {"enchantment_id": 1, "flat_cp": 5}),
        ("propose_enchantment_retire", {"enchantment_id": 1}),
        ("propose_enchanted_item", {"base_item_id": 1, "enchantment_id": 1}),
    ],
)
def test_stub_tool_refuses_and_creates_nothing(mcp, gm_connection, tool_name, kwargs):
    _, secret = gm_connection
    _, body = mcp(secret, tool_name, **kwargs)
    text = str(body)
    assert "not built yet" in text
    assert ProposedChange.objects.count() == 0


# --- Bundle wiring ---


@pytest.mark.story("A57")
def test_flat_key_order():
    keys = list(FLAT_KEYS)
    start = keys.index("items")
    assert keys[start : start + 5] == [
        "items",
        "enchantment_retires",
        "enchantment_updates",
        "enchantments",
        "enchanted_items",
    ]
    assert keys[start + 5] == "shops"


@pytest.mark.story("A57")
def test_flat_to_children_maps_new_keys_in_order():
    children = flat_to_children(
        {
            "enchanted_items": [
                {"temp_id": "$ei", "base_item_ref": "$sword", "enchantment_ref": "$ench"}
            ],
            "enchantments": [{"temp_id": "$ench", "name_pattern": "{base} +1"}],
            "enchantment_updates": [{"enchantment_id": 3}],
            "enchantment_retires": [{"enchantment_id": 4}, {"enchantment_id": 5}],
            "items": [{"temp_id": "$sword", "name": "Sword"}],
        }
    )
    assert [(c["temp_id"], c["kind"]) for c in children] == [
        ("$sword", "item_create"),
        ("$enchantment_retire1", "enchantment_retire"),
        ("$enchantment_retire2", "enchantment_retire"),
        ("$enchantment_update1", "enchantment_update"),
        ("$ench", "enchantment_create"),
        ("$ei", "enchanted_item_create"),
    ]


@pytest.mark.story("A57")
@pytest.mark.parametrize("key", ["enchantments", "enchanted_items"])
def test_ref_target_keys_need_temp_id(key):
    with pytest.raises(ChangeInvalid, match="temp_id is required"):
        flat_to_children({key: [{"name_pattern": "{base} +1"}]})


@pytest.mark.story("A57")
@pytest.mark.parametrize("key", ["enchantment_retires", "enchantment_updates", "enchantments"])
def test_new_keys_must_be_lists_of_objects(key):
    with pytest.raises(ChangeInvalid, match="must be a list"):
        flat_to_children({key: {"temp_id": "$x"}})
    with pytest.raises(ChangeInvalid, match="must be an object"):
        flat_to_children({key: ["nope"]})


@pytest.mark.story("A57")
def test_stock_with_only_enchantment_lines_parses():
    children = flat_to_children(
        {
            "stock": [
                {
                    "shop_id": 1,
                    "enchantment_lines": [{"enchantment_ref": "$ench"}, {"enchantment_id": 2}],
                }
            ]
        }
    )
    assert children[0]["kind"] == "shop_stock_update"


@pytest.mark.story("A57")
def test_stock_base_item_lines_parse():
    flat_to_children(
        {"stock": [{"shop_id": 1, "lines": [{"base_item_ref": "$sword", "enchantment_ref": "$e"}]}]}
    )


@pytest.mark.story("A57")
@pytest.mark.parametrize(
    "entry,message",
    [
        ({"shop_id": 1}, "non-empty lines or enchantment_lines"),
        ({"shop_id": 1, "lines": [{"quantity": 1}]}, "requires item_ref"),
        (
            {"shop_id": 1, "lines": [{"item_id": 1, "item_ref": "$a"}]},
            "both item_id and item_ref",
        ),
        (
            {"shop_id": 1, "lines": [{"base_item_id": 1, "base_item_ref": "$a"}]},
            "both base_item_id and base_item_ref",
        ),
        (
            {"shop_id": 1, "lines": [{"item_id": 1, "enchantment_id": 1, "enchantment_ref": "$a"}]},
            "both enchantment_id and enchantment_ref",
        ),
        (
            {"shop_id": 1, "enchantment_lines": [{"enchantment_id": 1, "enchantment_ref": "$a"}]},
            "both enchantment_id and enchantment_ref",
        ),
        ({"shop_id": 1, "enchantment_lines": [{"quantity": 1}]}, "requires enchantment_ref"),
        (
            {"shop_id": 1, "enchantment_lines": [{"enchantment_id": 1, "action": "remove"}]},
            "can only add",
        ),
    ],
)
def test_stock_entry_rules(entry, message):
    with pytest.raises(ChangeInvalid, match=message):
        flat_to_children({"stock": [entry]})


@pytest.mark.story("A57")
def test_ref_specs_rows():
    assert (None, None, "base_item_ref", "base_item_id", "item") in REF_SPECS[
        "enchanted_item_create"
    ]
    assert (None, None, "enchantment_ref", "enchantment_id", "enchantment") in REF_SPECS[
        "enchanted_item_create"
    ]
    stock = REF_SPECS["shop_stock_update"]
    assert ("lines", None, "base_item_ref", "base_item_id", "item") in stock
    assert ("lines", None, "enchantment_ref", "enchantment_id", "enchantment") in stock
    assert ("enchantment_lines", None, "enchantment_ref", "enchantment_id", "enchantment") in stock


# --- Refs through fake kinds ---


def _fake_kinds(monkeypatch):
    def create_validate(club, raw):
        return validate_enchantment_fields(club, raw)

    def create_apply(change, actor):
        return Enchantment.objects.create(
            club=change.club, name_pattern=change.payload["name_pattern"]
        )

    def item_validate(club, raw):
        base = Item.objects.filter(club=club, pk=raw.get("base_item_id")).first()
        ench = Enchantment.objects.filter(club=club, pk=raw.get("enchantment_id")).first()
        if base is None or ench is None:
            raise ChangeInvalid("Unknown base item or enchantment.")
        return {"base_item_id": base.pk, "enchantment_id": ench.pk}

    def item_apply(change, actor):
        payload = change.payload
        base = Item.objects.get(pk=payload["base_item_id"])
        ench = Enchantment.objects.get(pk=payload["enchantment_id"])
        return Item.objects.create(
            club=change.club,
            name=ench.name_pattern.replace("{base}", base.name),
            base_item=base,
            enchantment=ench,
        )

    def noop(*args, **kwargs):
        return {}

    def refuse_undo(change, actor):
        raise ChangeInvalid("no undo in tests")

    for key, validate, apply in (
        ("enchantment_create", create_validate, create_apply),
        ("enchanted_item_create", item_validate, item_apply),
    ):
        monkeypatch.setitem(
            change_kinds._KINDS,
            key,
            ChangeKind(
                key=key,
                label=key,
                validate=validate,
                snapshot=noop,
                apply=apply,
                undo=refuse_undo,
                diff=lambda change: [],
            ),
        )


@pytest.mark.story("A57")
def test_enchantment_refs_resolve_and_approve(monkeypatch, gm_connection, club, game_master):
    _fake_kinds(monkeypatch)
    conn, _ = gm_connection
    children = flat_to_children(
        {
            "items": [{"temp_id": "$sword", "name": "Sword"}],
            "enchantments": [{"temp_id": "$ench", "name_pattern": "{base} +1"}],
            "enchanted_items": [
                {"temp_id": "$ei", "base_item_ref": "$sword", "enchantment_ref": "$ench"}
            ],
        }
    )
    change, created = propose_bundle_svc(conn, children, name="Magic sword")
    assert created
    stored = {c.temp_id: c.payload for c in change.children.all()}
    assert stored["$ei"] == {"base_item_ref": "$sword", "enchantment_ref": "$ench"}

    approve(change, game_master)

    generated = Item.objects.get(club=club, name="Sword +1")
    assert generated.base_item.name == "Sword"
    assert generated.enchantment.name_pattern == "{base} +1"


@pytest.mark.story("A57")
def test_item_ref_may_point_at_an_enchanted_item(monkeypatch, gm_connection, club):
    """An enchanted item is an item, so an item_ref accepts it."""
    _fake_kinds(monkeypatch)
    conn, _ = gm_connection
    base = Item.objects.create(club=club, name="Sword")
    ench = Enchantment.objects.create(club=club, name_pattern="{base} +9")
    children = flat_to_children(
        {
            "enchanted_items": [
                {"temp_id": "$ei", "base_item_id": base.pk, "enchantment_id": ench.pk}
            ],
            "shops": [
                {
                    "temp_id": "$shop",
                    "name": "Smithy",
                    "buy_list": [{"item_ref": "$ei"}],
                }
            ],
        }
    )
    from agent_access.change_kinds.bundle import validate as bundle_validate

    try:
        bundle_validate(club, {"name": "x", "children": children})
    except ChangeInvalid as exc:
        # The shop may refuse other fields; the ref type check must not be the reason.
        assert "not a" not in str(exc)


@pytest.mark.story("A57")
def test_wrong_family_ref_is_refused(monkeypatch, gm_connection):
    _fake_kinds(monkeypatch)
    conn, _ = gm_connection
    children = flat_to_children(
        {
            "items": [{"temp_id": "$sword", "name": "Sword"}],
            "enchantments": [{"temp_id": "$ench", "name_pattern": "{base} +1"}],
            "enchanted_items": [
                {"temp_id": "$ei", "base_item_ref": "$sword", "enchantment_ref": "$sword"}
            ],
        }
    )
    with pytest.raises(ChangeInvalid, match=r"\$sword is a item, not a enchantment"):
        propose_bundle_svc(conn, children, name="Bad")


@pytest.mark.story("A57")
def test_duplicate_enchantment_target_is_refused(gm_connection, club):
    conn, _ = gm_connection
    children = flat_to_children(
        {
            "enchantment_updates": [{"enchantment_id": 7, "flat_cp": 1}],
            "enchantment_retires": [{"enchantment_id": 7}],
        }
    )
    with pytest.raises(ChangeInvalid, match="already the target"):
        propose_bundle_svc(conn, children, name="Dup")
