"""Traits become club tags (U323)."""

import importlib

import pytest
from django.apps import apps

from items.models import Enchantment, Item, ItemTag
from items.tests.factories import make_enchantment, make_item_tag
from items.trait_conversion import append_to_description, convert_traits, split_traits

pytestmark = pytest.mark.story("U323")


@pytest.mark.parametrize(
    ("text", "names", "extras"),
    [
        ("", [], []),
        ("Magical, Light", ["Magical", "Light"], []),
        ("magical, MAGICAL", ["magical"], []),
        ("Thrown (range 20/60)", ["Thrown"], ["range 20/60"]),
        ("Versatile (1d8, 1d10), Light", ["Versatile", "Light"], ["1d8, 1d10"]),
        ("['Weapon', 'Handaxe']", ["Weapon", "Handaxe"], []),
        ("Odd (a) (b)", ["Odd"], ["(a) (b)"]),
        ("(only brackets)", [], ["(only brackets)"]),
        ("x" * 41 + ", Ok", ["Ok"], ["x" * 41]),
        ("x" * 40, ["x" * 40], []),
    ],
)
def test_split_traits(text, names, extras):
    assert split_traits(text) == (names, extras)


def test_append_to_description():
    assert append_to_description("A", []) == "A"
    assert append_to_description("A", ["b", "c"]) == "A\n\nb\nc"
    assert append_to_description("", ["b"]) == "b"


def _run():
    out = []
    convert_traits(Item, Enchantment, ItemTag, out.append)
    return "".join(out)


def _names(item):
    return sorted(t.name for t in item.tags.all())


@pytest.mark.django_db
def test_case_reuses_existing_tag_and_reports(club):
    weapon = make_item_tag(club, "Weapon")
    item = Item.objects.create(club=club, name="Axe", traits="weapon, Light")
    report = _run()
    item.refresh_from_db()
    assert _names(item) == ["Light", "Weapon"]
    assert ItemTag.objects.filter(club=club).count() == 2
    assert item.traits == ""
    assert weapon.items.count() == 1
    assert "created tags: Light" in report
    assert "existing tags that gained items: Weapon (+1 item)" in report


@pytest.mark.django_db
def test_brackets_long_values_and_no_text_lost(club):
    long = "y" * 45
    item = Item.objects.create(
        club=club, name="Spear", description="Pointy.", traits=f"Thrown (range 20/60), {long}"
    )
    _run()
    item.refresh_from_db()
    assert _names(item) == ["Thrown"]
    assert item.description == f"Pointy.\n\nrange 20/60\n{long}"


@pytest.mark.django_db
def test_bracket_with_comma(club):
    item = Item.objects.create(club=club, name="Sword", traits="Versatile (1d8, 1d10)")
    _run()
    item.refresh_from_db()
    assert _names(item) == ["Versatile"]
    assert item.description == "1d8, 1d10"


@pytest.mark.django_db
def test_retired_tag_is_reused_and_stays_retired(club):
    tag = make_item_tag(club, "Old", retired=True)
    item = Item.objects.create(club=club, name="Relic", traits="old")
    _run()
    tag.refresh_from_db()
    assert tag.retired
    assert list(item.tags.all()) == [tag]
    assert ItemTag.objects.filter(club=club).count() == 1


@pytest.mark.django_db
def test_clubs_are_scoped(club, other_club):
    other_tag = make_item_tag(other_club, "Fire")
    a = Item.objects.create(club=club, name="A", traits="Fire")
    b = Item.objects.create(club=other_club, name="B", traits="Fire")
    _run()
    assert ItemTag.objects.filter(club=club, name="Fire").count() == 1
    assert ItemTag.objects.filter(club=other_club).count() == 1
    assert list(a.tags.all()) != [other_tag]
    assert list(a.tags.values_list("club", flat=True)) == [club.pk]
    assert list(b.tags.all()) == [other_tag]


@pytest.mark.django_db
def test_enchantment_traits_go_to_tags_added_and_generated_items_follow(club):
    from items.tests.factories import make_generated_item

    base = Item.objects.create(club=club, name="Axe", description="Sharp.")
    gate = make_item_tag(club, "Gate")
    base.tags.add(gate)
    ench = make_enchantment(
        club, description="Glows.", traits="Magical (faint)", require_all=[gate]
    )
    generated = make_generated_item(base, ench)
    Enchantment.objects.filter(pk=ench.pk).update(traits="Magical (faint)")
    _run()
    ench.refresh_from_db()
    generated.refresh_from_db()
    assert [t.name for t in ench.tags_added.all()] == ["Magical"]
    assert list(ench.require_all.all()) == [gate]
    assert not ench.require_any.exists() and not ench.require_none.exists()
    assert ench.description == "Glows.\n\nfaint"
    assert ench.traits == ""
    assert _names(generated) == ["Gate", "Magical"]
    assert generated.description == "Sharp.\n\nGlows.\n\nfaint"
    assert generated.traits == ""


@pytest.mark.django_db
def test_second_run_changes_nothing(club):
    Item.objects.create(club=club, name="Axe", traits="Weapon (x)")
    assert _run()
    assert _run() == ""
    assert ItemTag.objects.filter(club=club).count() == 1


@pytest.mark.django_db
def test_migration_runs_conversion(club):
    migration = importlib.import_module("items.migrations.0020_traits_to_tags")
    item = Item.objects.create(club=club, name="Axe", traits="Weapon")
    migration.convert(apps, None)
    assert _names(item) == ["Weapon"]
