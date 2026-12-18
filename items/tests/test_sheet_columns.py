import pytest
from django.core.exceptions import ValidationError

from core.csv_cells import safe_cell, unguard
from items import sheet_columns as sc
from items.models import Item
from items.tests.factories import (
    make_enchantment,
    make_generated_item,
    make_item_tag,
    make_stacked,
)

pytestmark = [pytest.mark.django_db]


def msg(func, *args):
    with pytest.raises(ValidationError) as exc:
        func(*args)
    return " ".join(exc.value.messages)


def fresh(item):
    return Item.objects.prefetch_related("tags").get(pk=item.pk)


@pytest.mark.story("U600")
def test_columns_and_editable_are_exact():
    assert sc.COLUMNS == (
        "id", "name", "rarity", "magic_type", "value_gp", "value_units", "unit_name",
        "weight_lb", "weight_units", "armor_base_ac", "armor_dex", "ac_bonus", "tags",
        "description", "retired", "generated",
    )  # fmt: skip
    assert sc.EDITABLE == (
        "value",
        "weight",
        "rarity",
        "tags",
        "armor_base_ac",
        "armor_dex",
        "ac_bonus",
    )


@pytest.mark.story("U600")
def test_export_row_plain_item(club):
    fire = make_item_tag(club, "fire")
    light = make_item_tag(club, "light")
    item = Item.objects.create(club=club, name="Torch", value_cp=1550, rarity="common")
    item.tags.set([light, fire])
    row = sc.export_row(fresh(item))
    assert row == [
        item.pk, "Torch", "common", "", "15.50", 1, "", "", 1, "", "", "",
        "fire; light", "", "no", "no",
    ]  # fmt: skip


@pytest.mark.story("U600")
def test_export_row_stacked_and_generated(club):
    parchment = make_stacked(club, "Parchment", "sheet", 5, 10)
    parchment.weight_hundredth_lb = 250
    parchment.weight_units = 10
    parchment.save()
    row = sc.export_row(fresh(parchment))
    assert row[4:9] == ["0.05", 10, "sheet", "2.50", 10]
    base = Item.objects.create(club=club, name="Sword", value_cp=1000)
    gen = make_generated_item(base, make_enchantment(club, flat_cp=500))
    assert sc.export_row(fresh(gen))[-1] == "yes"


@pytest.mark.story("U590")
def test_round_trip_with_guarded_text(club):
    tag = make_item_tag(club, "fire")
    item = Item.objects.create(
        club=club,
        name="=SUM(A1)",
        description="-danger",
        value_cp=1550,
        weight_hundredth_lb=25,
        rarity="very_rare",
    )
    item.tags.set([tag])
    row = sc.export_row(fresh(item))
    cells = [safe_cell(c) for c in row]
    assert unguard(cells[1]) == "=SUM(A1)"
    assert unguard(cells[sc.COLUMNS.index("description")]) == "-danger"
    text = dict(zip(sc.COLUMNS, (str(c) for c in cells), strict=True))
    values, errors = sc.parse_values(club, text)
    assert not errors
    assert sc.normalized(values) == sc.current_values(fresh(item))


@pytest.mark.story("U600")
@pytest.mark.parametrize(
    ("text", "cp"), [("15", 1500), ("15.5", 1550), ("0.05", 5), (" 7 ", 700), ("15.00", 1500)]
)
def test_parse_gp_accepts(text, cp):
    assert sc.parse_gp(text) == cp


@pytest.mark.story("U600")
@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "Enter a value in gp, such as 15 or 0.5."),
        ("-5", "The value cannot be negative."),
        ("'-5", "The value cannot be negative."),
        ("1.234", "Enter the value in gp with at most 2 decimals, such as 15 or 0.5."),
        ("1,500", "Enter the value in gp with at most 2 decimals, such as 15 or 0.5."),
        ("abc", "Enter the value in gp with at most 2 decimals, such as 15 or 0.5."),
        ("21474836.48", "The value must be at most 21474836.47 gp."),
    ],
)
def test_parse_gp_errors(text, message):
    assert msg(sc.parse_gp, text) == message


@pytest.mark.story("U600")
def test_parse_gp_max_ok():
    assert sc.parse_gp("21474836.47") == 2_147_483_647


@pytest.mark.story("U600")
def test_parse_lb():
    assert sc.parse_lb("") is None
    assert sc.parse_lb("2.5") == 250
    assert msg(sc.parse_lb, "-1") == "The weight cannot be negative."
    assert msg(sc.parse_lb, "x") == (
        "Enter the weight in lb with at most 2 decimals, such as 2 or 0.25. "
        "Leave it blank if unknown."
    )
    assert msg(sc.parse_lb, "21474836.48") == "The weight must be at most 21474836.47 lb."


@pytest.mark.story("U600")
def test_parse_rarity_and_magic_type():
    for text in ("very_rare", "Very rare", "VERY RARE"):
        assert sc.parse_rarity(text) == "very_rare"
    assert sc.parse_rarity("") == ""
    assert msg(sc.parse_rarity, "epic") == (
        'Unknown rarity "epic". Use one such as common, rare or very_rare.'
    )
    for text in ("wondrous", "Wondrous item", "WONDROUS"):
        assert sc.parse_magic_type(text) == "wondrous"
    assert sc.parse_magic_type("") == ""
    assert msg(sc.parse_magic_type, "gizmo") == (
        'Unknown magic type "gizmo". Use one such as potion, weapon or wondrous.'
    )


@pytest.mark.story("U600")
def test_parse_tags(club, other_club):
    giant = make_item_tag(club, "giant slayer")
    fire = make_item_tag(club, "fire")
    make_item_tag(other_club, "foreign")
    old = make_item_tag(club, "old", retired=True)
    assert sc.parse_tags(club, "") == []
    assert sc.parse_tags(club, "Giant_Slayer; fire; FIRE;;") == [fire, giant]
    assert msg(sc.parse_tags, club, "nope; foreign; fire") == "Unknown tags: nope, foreign."
    assert msg(sc.parse_tags, club, "old") == "Retired tags: old."
    assert msg(sc.parse_tags, club, "zzz; old") == "Unknown tags: zzz. Retired tags: old."
    item = Item.objects.create(club=club, name="Relic")
    item.tags.set([old])
    assert sc.parse_tags(club, "old", item) == [old]


@pytest.mark.story("U600")
def test_parse_values_only_given_columns(club):
    values, errors = sc.parse_values(club, {"value_gp": "2", "weight_lb": "x"})
    assert values == {"value": 200}
    assert list(errors) == ["weight"]


@pytest.mark.story("U600")
def test_apply_values(club, item):
    tag = make_item_tag(club, "fire")
    item.weight_hundredth_lb = 100
    item.save()
    sc.apply_values(item, {"value": 900, "weight": None, "rarity": "rare", "tags": [tag]})
    item = fresh(item)
    assert (item.value_cp, item.weight_hundredth_lb, item.rarity) == (900, None, "rare")
    assert list(item.tags.all()) == [tag]


@pytest.mark.story("U600")
def test_apply_values_refuses_generated_and_resyncs(club):
    base = Item.objects.create(club=club, name="Sword", value_cp=1000)
    gen = make_generated_item(base, make_enchantment(club, flat_cp=500))
    before = gen.value_cp
    with pytest.raises(ValidationError) as exc:
        sc.apply_values(gen, {"value": 1})
    assert exc.value.messages == [sc.GENERATED_REASON]
    assert fresh(gen).value_cp == before
    tag = make_item_tag(club, "fire")
    sc.apply_values(base, {"value": 2000, "tags": [tag]})
    gen = fresh(gen)
    assert gen.value_cp == 2500
    assert list(gen.tags.all()) == [tag]


@pytest.mark.story("U600")
def test_fingerprint(club, item):
    tag = make_item_tag(club, "fire")
    base = sc.fingerprint(fresh(item))
    assert sc.fingerprint(fresh(item)) == base
    assert len(base) == 12
    seen = {base}
    for field, value in [
        ("value_cp", 5),
        ("value_units", 3),
        ("weight_hundredth_lb", 50),
        ("weight_units", 4),
        ("rarity", "rare"),
    ]:
        setattr(item, field, value)
        item.save()
        seen.add(sc.fingerprint(fresh(item)))
    assert len(seen) == 6
    item.tags.add(tag)
    with_tag = sc.fingerprint(fresh(item))
    assert with_tag not in seen
    item.tags.remove(tag)
    assert sc.fingerprint(fresh(item)) in seen
    item.tags.add(tag)
    item.name, item.description, item.retired = "Other", "text", True
    item.save()
    assert sc.fingerprint(fresh(item)) == with_tag


@pytest.mark.story("U731")
@pytest.mark.parametrize(("text", "base"), [("14", 14), (" 14 ", 14), ("", None)])
def test_parse_base_ac(text, base):
    assert sc.parse_base_ac(text) == base


@pytest.mark.story("U731")
@pytest.mark.parametrize("text", ["abc", "1.5", "-3"])
def test_parse_base_ac_errors(text):
    assert "whole number" in msg(sc.parse_base_ac, text)


@pytest.mark.story("U731")
@pytest.mark.parametrize(
    ("text", "key"),
    [("max2", "max2"), ("Max2", "max2"), ("Full Dexterity (light)", "full"), ("", "")],
)
def test_parse_dex(text, key):
    assert sc.parse_dex(text) == key


@pytest.mark.story("U731")
def test_parse_dex_error():
    assert msg(sc.parse_dex, "heavy") == 'Unknown Dexterity rule "heavy". Use full, max2 or none.'


@pytest.mark.story("U731")
@pytest.mark.parametrize(("text", "n"), [("+2", 2), ("'-1", -1), ("2", 2), ("", None)])
def test_parse_ac_bonus(text, n):
    assert sc.parse_ac_bonus(text) == n


@pytest.mark.story("U731")
def test_parse_ac_bonus_error():
    assert "whole number" in msg(sc.parse_ac_bonus, "two")


@pytest.mark.story("U731")
def test_armor_cross_field_errors(club):
    item = Item.objects.create(club=club, name="Mail", armor_base_ac=14, armor_dex="max2")
    _, errors = sc.parse_values(club, {"armor_dex": "full"}, item)
    assert errors == {}
    _, errors = sc.parse_values(club, {"armor_dex": "full"})
    assert errors == {"armor_dex": "A Dexterity rule needs a base AC."}
    _, errors = sc.parse_values(club, {"ac_bonus": "0"})
    assert list(errors) == ["ac_bonus"]
    _, errors = sc.parse_values(club, {"armor_base_ac": ""}, item)
    assert errors == {"armor_dex": "A Dexterity rule needs a base AC."}


@pytest.mark.story("U731")
def test_armor_round_trip_and_fingerprint(club):
    item = Item.objects.create(club=club, name="Mail", armor_base_ac=14, armor_dex="max2")
    cells = dict(zip(sc.COLUMNS, (str(c) for c in sc.export_row(fresh(item))), strict=True))
    assert (cells["armor_base_ac"], cells["armor_dex"], cells["ac_bonus"]) == ("14", "max2", "")
    values, errors = sc.parse_values(club, cells, item)
    assert not errors
    assert sc.normalized(values) == sc.current_values(fresh(item))
    before = sc.fingerprint(fresh(item))
    sc.apply_values(item, {"ac_bonus": 1})
    assert sc.fingerprint(fresh(item)) != before
    assert fresh(item).ac_bonus == 1
