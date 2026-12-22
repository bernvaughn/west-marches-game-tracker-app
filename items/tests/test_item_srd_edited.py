"""U879: a club change to a seeded field of an SRD item sets srd_edited."""

import pytest
from django.urls import reverse

from items import sheet_columns as sc
from items.forms import ItemForm
from items.models import Item
from items.tests.factories import make_item_tag
from items.tests.test_leaves_behind import _form_data
from starting_equipment.seeding import _create_items

pytestmark = [pytest.mark.story("U879"), pytest.mark.django_db]


def _srd(club, name="Rope", **kw):
    kw.setdefault("value_cp", 5000)
    return Item.objects.create(club=club, name=name, is_srd=True, **kw)


def _save(club, item, **overrides):
    overrides.setdefault("value_gp", "50")
    data = _form_data(name=item.name, rarity="common", magic_type="")
    data.pop("value")
    data.update({"value_pp": "", "value_sp": "", "value_cp": ""})
    data.update(overrides)
    form = ItemForm(data=data, club=club, instance=item)
    assert form.is_valid(), form.errors
    return form.save()


def test_form_price_change_sets_flag(club):
    item = _save(club, _srd(club), value_gp="60")
    item.refresh_from_db()
    assert item.srd_edited


def test_form_save_without_change_keeps_flag_off(club):
    item = _save(club, _srd(club))
    item.refresh_from_db()
    assert not item.srd_edited


def test_form_unchanged_stacked_item_keeps_flag_off(club):
    item = _srd(club, "Arrows", is_stacked=True, unit_name="arrow", value_units=20)
    saved = _save(club, item, is_stacked="on", unit_name="arrow", value_units="20")
    saved.refresh_from_db()
    assert not saved.srd_edited


def test_form_change_on_plain_item_never_sets_flag(club):
    item = Item.objects.create(club=club, name="Rope", value_cp=5000)
    _save(club, item, value_gp="60")
    item.refresh_from_db()
    assert not item.srd_edited


def test_apply_values_value_change_sets_flag(club):
    item = _srd(club)
    sc.apply_values(item, {"value": 900})
    item.refresh_from_db()
    assert item.srd_edited


def test_apply_values_weight_change_sets_flag(club):
    item = _srd(club, weight_hundredth_lb=100)
    sc.apply_values(item, {"weight": 200})
    item.refresh_from_db()
    assert item.srd_edited


def test_apply_values_tags_rarity_and_same_value_keep_flag_off(club):
    item = _srd(club)
    tag = make_item_tag(club, "fire")
    sc.apply_values(item, {"value": 5000, "rarity": "rare", "tags": [tag]})
    item.refresh_from_db()
    assert not item.srd_edited


def test_reseed_keeps_edited_ammo_row(club):
    _create_items(club)
    arrows = Item.objects.get(club=club, name="Arrows")
    arrows.is_stacked = False
    arrows.value_units = 1
    arrows.srd_edited = True
    arrows.save()
    _create_items(club)
    arrows.refresh_from_db()
    assert not arrows.is_stacked
    assert arrows.value_units == 1


def test_pages_show_edited_and_plain_marks(login, club, club_admin):
    edited = _srd(club, "Editedthing", srd_edited=True)
    _srd(club, "Plainthing")
    client = login(club_admin)
    index = client.get(reverse("items:index", args=[club.slug])).content.decode()
    assert index.count("SRD, edited</span>") == 1
    assert index.count("SRD</span>") == 1
    detail = client.get(reverse("items:detail", args=[club.slug, edited.pk])).content.decode()
    assert "SRD, edited</span>" in detail
    picker = client.get(reverse("items:picker_search", args=[club.slug]) + "?q=thing")
    html = picker.content.decode()
    assert html.count("SRD, edited</span>") == 1
    assert html.count("SRD</span>") == 1
