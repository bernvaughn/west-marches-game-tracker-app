"""Tests for ShopDepartment, the department helpers, and shelf grouping (U259-U261, U267)."""

from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from items.tests.factories import make_item_tag
from shops.departments import (
    department_tag_names,
    set_departments,
    validate_department_tags,
)
from shops.models import MAX_DEPARTMENTS, ShopDepartment, ShopStock
from shops.shelves import Section, Shelves, group_rows
from shops.tests.conftest import make_departments

pytestmark = [pytest.mark.django_db, pytest.mark.story("U259")]


def _tag(club, name, retired=False):
    return make_item_tag(club, name, retired=retired)


# --- model -----------------------------------------------------------------


def test_model_unique_tag_per_shop(club, shop):
    tag = _tag(club, "weapon")
    make_departments(shop, tag)
    with pytest.raises(IntegrityError):
        ShopDepartment.objects.create(shop=shop, tag=tag, position=2)


def test_model_unique_position_per_shop(club, shop):
    make_departments(shop, _tag(club, "weapon"), _tag(club, "potion"))
    with pytest.raises(IntegrityError):
        ShopDepartment.objects.create(shop=shop, tag=_tag(club, "armor"), position=1)


def test_model_position_at_least_one(club, shop):
    with pytest.raises(IntegrityError):
        ShopDepartment.objects.create(shop=shop, tag=_tag(club, "weapon"), position=0)


def test_model_cascades_on_shop_delete(club, shop):
    make_departments(shop, _tag(club, "weapon"))
    shop.delete()
    assert ShopDepartment.objects.count() == 0


def test_model_cascades_on_tag_delete(club, shop):
    tag = _tag(club, "weapon")
    make_departments(shop, tag)
    tag.delete()
    assert ShopDepartment.objects.count() == 0


def test_ordered_departments_returns_list_in_position_order(club, shop):
    potion = _tag(club, "potion")
    weapon = _tag(club, "weapon")
    make_departments(shop, weapon, potion)
    departments = shop.ordered_departments()
    assert isinstance(departments, list)
    assert [d.tag.name for d in departments] == ["weapon", "potion"]
    assert [d.position for d in departments] == [1, 2]


def test_model_is_club_scoped(club, other_club, shop, other_shop):
    tag = _tag(club, "weapon")
    make_departments(shop, tag)
    assert list(ShopDepartment.objects.for_club(club)) == list(shop.departments.all())
    assert list(ShopDepartment.objects.for_club(other_club)) == []


# --- helpers ---------------------------------------------------------------


def test_validate_refuses_other_club_tag(club, other_club, shop):
    foreign = _tag(other_club, "weapon")
    with pytest.raises(ValidationError, match="weapon"):
        validate_department_tags(club, [foreign])


def test_validate_refuses_repeated_tag(club):
    tag = _tag(club, "weapon")
    with pytest.raises(ValidationError, match="more than once"):
        validate_department_tags(club, [tag, tag])


def test_validate_refuses_more_than_max(club):
    tags = [_tag(club, f"Tag {n}") for n in range(MAX_DEPARTMENTS + 1)]
    with pytest.raises(ValidationError, match="at most"):
        validate_department_tags(club, tags)


def test_validate_accepts_max_and_retired(club):
    tags = [_tag(club, f"Tag {n}") for n in range(MAX_DEPARTMENTS)]
    tags[0].retired = True
    tags[0].save()
    assert validate_department_tags(club, tags) == tags


def test_set_departments_replaces_and_reorders(club, shop):
    weapon = _tag(club, "weapon")
    potion = _tag(club, "potion")
    make_departments(shop, weapon, potion)
    result = set_departments(shop, [potion, weapon])
    assert [d.tag.name for d in result] == ["potion", "weapon"]
    assert [d.position for d in shop.ordered_departments()] == [1, 2]


def test_set_departments_empty_clears(club, shop):
    make_departments(shop, _tag(club, "weapon"))
    assert set_departments(shop, []) == []
    assert shop.departments.count() == 0


def test_set_departments_failed_validation_keeps_old_rows(club, other_club, shop):
    weapon = _tag(club, "weapon")
    make_departments(shop, weapon)
    foreign = _tag(other_club, "foreign")
    with pytest.raises(ValidationError):
        set_departments(shop, [foreign])
    assert [d.tag_id for d in shop.ordered_departments()] == [weapon.pk]


def test_department_tag_names_in_order_including_retired(club, shop):
    weapon = _tag(club, "weapon", retired=True)
    potion = _tag(club, "potion")
    make_departments(shop, weapon, potion)
    assert department_tag_names(shop) == ["weapon", "potion"]


# --- group_rows (pure, stubbed rows) ---------------------------------------


class _Tags:
    def __init__(self, tags):
        self._tags = tags

    def all(self):
        return self._tags


def _row(*tags):
    return SimpleNamespace(item=SimpleNamespace(tags=_Tags(list(tags))))


def _dept(tag, position, retired=False):
    return SimpleNamespace(
        tag_id=tag.pk,
        tag=SimpleNamespace(name=tag.name, retired=retired),
        position=position,
    )


@pytest.mark.story("U260")
def test_group_rows_first_matching_department_wins(club):
    weapon = _tag(club, "weapon")
    potion = _tag(club, "potion")
    departments = [_dept(potion, 1), _dept(weapon, 2)]
    row = _row(weapon, potion)
    result = group_rows([row], departments)
    assert not result.plain
    assert [(s.key, s.tag_name, s.rows) for s in result.sections] == [
        (str(potion.pk), "potion", [row])
    ]


@pytest.mark.story("U260")
def test_group_rows_item_without_listed_tag_goes_to_general_last(club):
    weapon = _tag(club, "weapon")
    departments = [_dept(weapon, 1)]
    tagged = _row(weapon)
    untagged = _row()
    result = group_rows([untagged, tagged], departments)
    assert [(s.key, s.tag_name) for s in result.sections] == [
        (str(weapon.pk), "weapon"),
        ("general", None),
    ]
    assert result.sections[1].rows == [untagged]


@pytest.mark.story("U261")
def test_group_rows_drops_empty_sections_and_general_when_unneeded(club):
    weapon = _tag(club, "weapon")
    potion = _tag(club, "potion")
    departments = [_dept(weapon, 1), _dept(potion, 2)]
    row = _row(weapon)
    result = group_rows([row], departments)
    assert [(s.key, s.tag_name) for s in result.sections] == [(str(weapon.pk), "weapon")]


@pytest.mark.story("U260")
def test_group_rows_skips_retired_department(club):
    retired_tag = _tag(club, "old", retired=True)
    weapon = _tag(club, "weapon")
    departments = [_dept(retired_tag, 1, retired=True), _dept(weapon, 2)]
    row = _row(retired_tag, weapon)
    result = group_rows([row], departments)
    assert [(s.key, s.tag_name) for s in result.sections] == [(str(weapon.pk), "weapon")]


@pytest.mark.story("U260")
def test_group_rows_retired_department_falls_through_to_general(club):
    retired_tag = _tag(club, "old", retired=True)
    row = _row(retired_tag)
    result = group_rows([row], [_dept(retired_tag, 1, retired=True)])
    assert result.plain
    assert result.sections == [Section(key="plain", tag_name=None, rows=[row])]


@pytest.mark.story("U261")
def test_group_rows_empty_list_gives_one_plain_section(club):
    row = _row()
    result = group_rows([row], [])
    assert result.plain
    assert result.sections == [Section(key="plain", tag_name=None, rows=[row])]


@pytest.mark.story("U267")
def test_group_rows_no_rows_gives_empty_plain(club):
    assert group_rows([], []) == Shelves(sections=[], plain=True)
    weapon = _tag(club, "weapon")
    assert group_rows([], [_dept(weapon, 1)]).sections == []


@pytest.mark.story("U260")
def test_group_rows_keeps_input_order_inside_section(club):
    weapon = _tag(club, "weapon")
    departments = [_dept(weapon, 1)]
    rows = [_row(weapon), _row(), _row(weapon)]
    result = group_rows(rows, departments)
    assert result.sections[0].rows == [rows[0], rows[2]]
    assert result.sections[1].rows == [rows[1]]


# --- group_rows against the database ----------------------------------------


@pytest.mark.story("U260")
def test_group_rows_with_real_stock_runs_no_queries_after_prefetch(
    club, shop, django_assert_num_queries
):
    weapon = _tag(club, "weapon")
    potion = _tag(club, "potion")
    make_departments(shop, potion, weapon)
    sword = club.items.create(name="Sword", value_cp=1500)
    sword.tags.add(weapon)
    potion_item = club.items.create(name="Potion of Healing", value_cp=5000)
    potion_item.tags.add(potion)
    arrows = club.items.create(name="Arrows", value_cp=100)
    ShopStock.objects.create(shop=shop, item=sword, quantity=3)
    ShopStock.objects.create(shop=shop, item=sword, quantity=1, bundle_units=20)
    ShopStock.objects.create(shop=shop, item=potion_item, quantity=0)
    ShopStock.objects.create(shop=shop, item=arrows, quantity=5)

    rows = list(
        ShopStock.objects.filter(shop=shop).select_related("item").prefetch_related("item__tags")
    )
    departments = shop.ordered_departments()
    with django_assert_num_queries(0):
        result = group_rows(rows, departments)
    sections = {s.key: s for s in result.sections}
    assert sections[str(potion.pk)].tag_name == "potion"
    assert [r.item.name for r in sections[str(potion.pk)].rows] == ["Potion of Healing"]
    # Both bundle lines of the sword land in the same department, in input order.
    assert [r.bundle_units for r in sections[str(weapon.pk)].rows] == [1, 20]
    assert sections["general"].rows[0].item.name == "Arrows"
    assert [s.key for s in result.sections] == [str(potion.pk), str(weapon.pk), "general"]
