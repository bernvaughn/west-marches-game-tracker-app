"""U718: items that come from the SRD carry a mark, in new and existing clubs."""

import importlib

import pytest
from django.apps import apps
from django.urls import reverse

from accounts.club_seeding import seed_new_club
from items.models import Item
from items.spell_scrolls import import_spell_scrolls
from items.tests.factories import make_enchantment

pytestmark = [pytest.mark.story("U718"), pytest.mark.django_db]


def _srd(club, name):
    return Item.objects.get(club=club, name=name).is_srd


def test_new_club_marks_srd_items_only(club):
    seed_new_club(club)
    for name in ["Longsword", "Explorer's Pack", "Backpack"]:
        assert _srd(club, name), name
    not_srd = Item.objects.filter(
        club=club, name__in=["Wooden Shield", "Prayer Book", "Vestments", "Uniform"]
    )
    assert not_srd.exists()
    assert not not_srd.filter(is_srd=True).exists()
    bags = Item.objects.filter(club=club, name__icontains="coin bag")
    assert bags.exists()
    assert not bags.filter(is_srd=True).exists()
    assert not Item.objects.filter(club=club, enchantment__isnull=False, is_srd=True).exists()


def test_imported_spell_scrolls_are_marked(club):
    import_spell_scrolls(club, [3], {3: 10000})
    scrolls = Item.objects.filter(club=club, name__startswith="Spell Scroll: ")
    assert scrolls.exists()
    assert not scrolls.filter(is_srd=False).exists()


def test_migration_marks_existing_items(club):
    for name in ["Longsword", "Spell Scroll: Fireball", "Uniform", "Spell Scroll: My Homebrew"]:
        Item.objects.create(club=club, name=name, value_cp=1)
    base = Item.objects.get(club=club, name="Longsword")
    enchantment = make_enchantment(club)
    Item.objects.create(
        club=club, name="Longsword +1", value_cp=1, base_item=base, enchantment=enchantment
    )
    importlib.import_module("items.migrations.0027_mark_srd_items").mark_srd_items(apps, None)
    assert _srd(club, "Longsword")
    assert _srd(club, "Spell Scroll: Fireball")
    assert not _srd(club, "Uniform")
    assert not _srd(club, "Spell Scroll: My Homebrew")
    assert Item.objects.get(club=club, name="Longsword +1").is_srd is False


def test_list_detail_modal_and_picker_show_badge(login, club, club_admin):
    Item.objects.create(club=club, name="Srdthing", value_cp=1, is_srd=True)
    Item.objects.create(club=club, name="Ownthing", value_cp=1)
    client = login(club_admin)
    srd = Item.objects.get(name="Srdthing")
    own = Item.objects.get(name="Ownthing")
    badge = "SRD</span>"
    index = client.get(reverse("items:index", args=[club.slug])).content.decode()
    assert badge in index
    assert index.count(badge) == 1
    detail = reverse("items:detail", args=[club.slug, srd.pk])
    assert badge in client.get(detail).content.decode()
    assert (
        badge not in client.get(reverse("items:detail", args=[club.slug, own.pk])).content.decode()
    )
    picker = client.get(reverse("items:picker_search", args=[club.slug]) + "?q=thing")
    html = picker.content.decode()
    assert html.count(badge) == 1
    assert html.index("Srdthing") < html.index(badge)
