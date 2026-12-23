"""Tests for the kit entry editor, pages and helpers that handle choice options. Story U881."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse

from character_options.models import CharacterClass
from items.models import Item
from items.services_rename.repoint import _repoint_fk
from starting_equipment.edition_templates import _copy_custom_entries
from starting_equipment.forms import BackgroundLineForm, ClassLineForm
from starting_equipment.models import (
    StartingEquipmentBackgroundEntry,
    StartingEquipmentBackgroundLine,
    StartingEquipmentClassEntry,
    StartingEquipmentClassLine,
    StartingEquipmentTemplate,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U881")]


def url(name, club, *ids):
    keys = ["template_pk", "pk"][: len(ids)]
    kwargs = {"club_slug": club.slug, **dict(zip(keys, ids, strict=True))}
    return reverse(f"starting_equipment:{name}", kwargs=kwargs)


def formset_data(prefix, rows):
    data = {
        f"{prefix}-TOTAL_FORMS": str(len(rows)),
        f"{prefix}-INITIAL_FORMS": "0",
        f"{prefix}-MIN_NUM_FORMS": "0",
        f"{prefix}-MAX_NUM_FORMS": "1000",
    }
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"{prefix}-{i}-{key}"] = value
    return data


def choice_rows(a, b):
    return [
        {
            "item": a.pk,
            "quantity": "1",
            "is_choice": "on",
            "choice_group": "armor",
            "choice_option": "leather",
            "coins_cp": "400",
        },
        {
            "item": b.pk,
            "quantity": "2",
            "is_choice": "on",
            "choice_group": "armor",
            "choice_option": "leather",
            "coins_cp": "",
        },
    ]


@pytest.fixture
def items(club):
    return (
        Item.objects.create(club=club, name="Leather Armor", value_cp=1000),
        Item.objects.create(club=club, name="Longbow", value_cp=5000),
    )


def test_class_entry_saves_and_reloads_option_and_coins(
    club_admin_client, club, template, class_option_fighter, items
):
    data = {"class_option": class_option_fighter.pk, "min_level": 1, "max_level": 20}
    data["coins_cp"] = 0
    prefix = "lines"
    data.update(formset_data(prefix, choice_rows(*items)))
    resp = club_admin_client.post(url("class_entry_create", club, template.pk), data)
    assert resp.status_code == 302
    entry = StartingEquipmentClassEntry.objects.get(template=template)
    lines = list(entry.lines.order_by("id"))
    assert [(ln.choice_option, ln.coins_cp) for ln in lines] == [("leather", 400), ("leather", 0)]
    html = club_admin_client.get(url("class_entry_edit", club, template.pk, entry.pk)).content
    assert b'value="leather"' in html
    assert b'value="400"' in html


def test_background_entry_saves_and_reloads_option_and_coins(
    club_admin_client, club, template, bg_option_acolyte, items
):
    data = {"background_option": bg_option_acolyte.pk, "coins_cp": 0}
    data.update(formset_data("lines", choice_rows(*items)))
    resp = club_admin_client.post(url("background_entry_create", club, template.pk), data)
    assert resp.status_code == 302
    entry = StartingEquipmentBackgroundEntry.objects.get(template=template)
    assert [ln.coins_cp for ln in entry.lines.order_by("id")] == [400, 0]
    html = club_admin_client.get(url("background_entry_edit", club, template.pk, entry.pk)).content
    assert b'value="leather"' in html


@pytest.mark.parametrize("form_class", [ClassLineForm, BackgroundLineForm])
@pytest.mark.parametrize(
    "extra",
    [
        {"choice_option": "x"},
        {"choice_option": "x", "is_choice": "on"},
        {"choice_option": "x", "choice_group": "g"},
    ],
)
def test_option_without_choice_group_is_refused(club, items, form_class, extra):
    form = form_class(data={"item": items[0].pk, "quantity": "1", **extra}, club=club)
    assert not form.is_valid()
    assert "choice_option" in form.errors


@pytest.mark.parametrize("form_class", [ClassLineForm, BackgroundLineForm])
def test_option_with_group_is_valid_and_blank_coins_is_zero(club, items, form_class):
    data = {
        "item": items[0].pk,
        "quantity": "1",
        "is_choice": "on",
        "choice_group": "g",
        "choice_option": "x",
    }
    form = form_class(data=data, club=club)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["coins_cp"] == 0


def test_pages_show_option_and_line_coins(club_admin_client, club, template, class_entry, items):
    StartingEquipmentClassLine.objects.create(
        class_entry=class_entry,
        item=items[0],
        is_choice=True,
        choice_group="armor",
        choice_option="leather",
        coins_cp=400,
    )
    list_html = club_admin_client.get(url("class_entry_list", club, template.pk)).content.decode()
    assert "(choice: armor, option leather)" in list_html
    assert '+ <span class="coin coin-gp">4 ' in list_html
    detail_url = reverse(
        "starting_equipment:template_detail", kwargs={"club_slug": club.slug, "pk": template.pk}
    )
    detail_html = club_admin_client.get(detail_url).content.decode()
    assert "[Choice: armor, option leather]" in detail_html
    assert '+ <span class="coin coin-gp">4 ' in detail_html


def test_template_copy_keeps_option_and_coins(club, items):
    old = StartingEquipmentTemplate.objects.create(club=club, name="Old")
    new = StartingEquipmentTemplate.objects.create(club=club, name="New")
    custom = CharacterClass.objects.create(club=club, name="Homebrew")
    entry = StartingEquipmentClassEntry.objects.create(
        template=old, class_option=custom, min_level=1, max_level=20, coins_cp=0
    )
    StartingEquipmentClassLine.objects.create(
        class_entry=entry,
        item=items[0],
        is_choice=True,
        choice_group="g",
        choice_option="x",
        coins_cp=400,
    )
    bg = StartingEquipmentBackgroundEntry.objects.create(
        template=old, background_option=_custom_background(club), coins_cp=0
    )
    StartingEquipmentBackgroundLine.objects.create(
        background_entry=bg,
        item=items[1],
        is_choice=True,
        choice_group="g",
        choice_option="y",
        coins_cp=7,
    )

    class Report:
        copied = []

    _copy_custom_entries(old, new, Report())
    line = StartingEquipmentClassLine.objects.get(class_entry__template=new)
    assert (line.choice_option, line.coins_cp) == ("x", 400)
    bline = StartingEquipmentBackgroundLine.objects.get(background_entry__template=new)
    assert (bline.choice_option, bline.coins_cp) == ("y", 7)


def _custom_background(club):
    from character_options.models import Background

    return Background.objects.create(club=club, name="Homebrew Background")


def test_rename_merge_keeps_two_options_apart(club, template, class_entry):
    a = Item.objects.create(club=club, name="A", value_cp=1)
    b = Item.objects.create(club=club, name="B", value_cp=1)
    for item, option in ((a, "x"), (b, "y")):
        StartingEquipmentClassLine.objects.create(
            class_entry=class_entry,
            item=item,
            is_choice=True,
            choice_group="g",
            choice_option=option,
        )
    _repoint_fk(b, a, lambda msg: None)
    got = sorted(class_entry.lines.values_list("item__name", "choice_option", "quantity"))
    assert got == [("A", "x", 1), ("A", "y", 1)]


def test_bundle_convert_keeps_two_options_apart(club, template, class_entry):
    bundle = Item.objects.create(club=club, name="Crossbow Bolts (20)", value_cp=100)
    unit = Item.objects.create(club=club, name="Crossbow Bolt", value_cp=1)
    for item, option in ((bundle, "x"), (unit, "y")):
        StartingEquipmentClassLine.objects.create(
            class_entry=class_entry,
            item=item,
            quantity=1,
            is_choice=True,
            choice_group="g",
            choice_option=option,
        )
    call_command("convert_seeded_bundles", "--club", club.slug, "--apply", stdout=StringIO())
    got = sorted(class_entry.lines.values_list("item__name", "choice_option", "quantity"))
    assert got == [("Crossbow Bolts", "x", 20), ("Crossbow Bolts", "y", 1)]
