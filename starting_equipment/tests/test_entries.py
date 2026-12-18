"""Tests for starting equipment entry management views."""

from html.parser import HTMLParser

import pytest
from django.urls import reverse

from character_options.models import CharacterClass
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentBackgroundEntry,
    StartingEquipmentClassEntry,
    StartingEquipmentLevelCoins,
)

pytestmark = [pytest.mark.django_db]


def url(name, club, template_pk=None, pk=None):
    args = [club.slug]
    if template_pk is not None:
        args.append(template_pk)
    if pk is not None:
        args.append(pk)
    return reverse(f"starting_equipment:{name}", args=args)


def formset_data(total=1, initial=0, **extra):
    data = {
        "lines-TOTAL_FORMS": str(total),
        "lines-INITIAL_FORMS": str(initial),
        "lines-MIN_NUM_FORMS": "0",
        "lines-MAX_NUM_FORMS": "1000",
    }
    for key, value in extra.items():
        data[f"lines-0-{key}"] = str(value)
    return data


# ---------------------------------------------------------------------------
# Class entries
# ---------------------------------------------------------------------------


class TestClassEntry:
    def test_list(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("class_entry_list", club, template.pk))
        assert r.status_code == 200

    def test_create(self, login, club_admin, club, template, class_item, class_option_fighter):
        c = login(club_admin)
        # Reuse the seeded Paladin class option to test creation
        paladin_class = CharacterClass.objects.get(club=club, name="Paladin")
        data = {
            "class_option": str(paladin_class.pk),
            "min_level": 1,
            "max_level": 20,
            "coins_cp": 500,
            **formset_data(item=class_item.pk, quantity="1", choice_group=""),
        }
        r = c.post(url("class_entry_create", club, template.pk), data)
        assert r.status_code == 302
        entry = StartingEquipmentClassEntry.objects.get(
            template=template, class_option=paladin_class
        )
        assert entry.coins_cp == 500
        assert entry.class_option == paladin_class
        assert entry.lines.filter(item=class_item, quantity=1).exists()

    def test_edit(self, login, club_admin, club, template, class_item, class_option_fighter):
        entry = StartingEquipmentClassEntry.objects.create(
            template=template,
            class_option=class_option_fighter,
            min_level=1,
            max_level=20,
            coins_cp=100,
        )
        c = login(club_admin)
        r = c.get(url("class_entry_edit", club, template.pk, entry.pk))
        assert r.status_code == 200
        data = {
            "class_option": str(class_option_fighter.pk),
            "min_level": 3,
            "max_level": 10,
            "coins_cp": 750,
            **formset_data(item=class_item.pk, quantity="2", choice_group=""),
        }
        r = c.post(url("class_entry_edit", club, template.pk, entry.pk), data)
        assert r.status_code == 302
        entry.refresh_from_db()
        assert entry.min_level == 3 and entry.max_level == 10 and entry.coins_cp == 750
        assert entry.class_option == class_option_fighter
        assert entry.lines.filter(item=class_item, quantity=2).exists()

    def test_delete(self, login, club_admin, club, template, class_option_fighter):
        entry = StartingEquipmentClassEntry.objects.create(
            template=template,
            class_option=class_option_fighter,
            min_level=1,
            max_level=20,
            coins_cp=50,
        )
        c = login(club_admin)
        r = c.post(url("class_entry_delete", club, template.pk, entry.pk))
        assert r.status_code == 302
        assert not StartingEquipmentClassEntry.objects.filter(pk=entry.pk).exists()

    def test_create_requires_class_option(self, login, club_admin, club, template, class_item):
        c = login(club_admin)
        data = {
            "class_option": "",
            "min_level": 1,
            "max_level": 20,
            "coins_cp": 500,
            **formset_data(item=class_item.pk, quantity="1", choice_group=""),
        }
        r = c.post(url("class_entry_create", club, template.pk), data)
        assert r.status_code == 200
        assert "class_option" in r.context["form"].errors
        assert not StartingEquipmentClassEntry.objects.filter(template=template).exists()

    def test_form_renders_class_option_picker(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("class_entry_create", club, template.pk))
        assert r.status_code == 200
        html = r.content.decode()
        assert "<select" in html
        assert 'name="class_option"' in html


# ---------------------------------------------------------------------------
# Background entries
# ---------------------------------------------------------------------------


class TestBackgroundEntry:
    def test_list(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("background_entry_list", club, template.pk))
        assert r.status_code == 200

    def test_create(self, login, club_admin, club, template, class_item, bg_option_acolyte):
        c = login(club_admin)
        data = {
            "background_option": str(bg_option_acolyte.pk),
            "coins_cp": 300,
            **formset_data(item=class_item.pk, quantity="1", choice_group=""),
        }
        r = c.post(url("background_entry_create", club, template.pk), data)
        assert r.status_code == 302
        entry = StartingEquipmentBackgroundEntry.objects.get(
            template=template, background_option=bg_option_acolyte
        )
        assert entry.coins_cp == 300
        assert entry.background_option == bg_option_acolyte
        assert entry.lines.filter(item=class_item, quantity=1).exists()

    def test_edit(self, login, club_admin, club, template, class_item, bg_option_acolyte):
        entry = StartingEquipmentBackgroundEntry.objects.create(
            template=template, background_option=bg_option_acolyte, coins_cp=100
        )
        c = login(club_admin)
        data = {
            "background_option": str(bg_option_acolyte.pk),
            "coins_cp": 400,
            **formset_data(item=class_item.pk, quantity="3", choice_group=""),
        }
        r = c.post(url("background_entry_edit", club, template.pk, entry.pk), data)
        assert r.status_code == 302
        entry.refresh_from_db()
        assert entry.coins_cp == 400
        assert entry.background_option == bg_option_acolyte
        assert entry.lines.filter(item=class_item, quantity=3).exists()

    def test_delete(self, login, club_admin, club, template, bg_option_acolyte):
        entry = StartingEquipmentBackgroundEntry.objects.create(
            template=template, background_option=bg_option_acolyte, coins_cp=100
        )
        c = login(club_admin)
        r = c.post(url("background_entry_delete", club, template.pk, entry.pk))
        assert r.status_code == 302
        assert not StartingEquipmentBackgroundEntry.objects.filter(pk=entry.pk).exists()

    def test_create_requires_background_option(self, login, club_admin, club, template, class_item):
        c = login(club_admin)
        data = {
            "background_option": "",
            "coins_cp": 300,
            **formset_data(item=class_item.pk, quantity="1", choice_group=""),
        }
        r = c.post(url("background_entry_create", club, template.pk), data)
        assert r.status_code == 200
        assert "background_option" in r.context["form"].errors
        assert not StartingEquipmentBackgroundEntry.objects.filter(template=template).exists()

    def test_form_renders_background_option_picker(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("background_entry_create", club, template.pk))
        assert r.status_code == 200
        html = r.content.decode()
        assert "<select" in html
        assert 'name="background_option"' in html


# ---------------------------------------------------------------------------
# Level coins
# ---------------------------------------------------------------------------


class TestLevelCoins:
    def test_list(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("level_coins_list", club, template.pk))
        assert r.status_code == 200

    def test_create(self, login, club_admin, club, template):
        c = login(club_admin)
        data = {"level": "3", "coins_cp": "900"}
        r = c.post(url("level_coins_create", club, template.pk), data)
        assert r.status_code == 302
        assert StartingEquipmentLevelCoins.objects.get(template=template, level=3, coins_cp=900)

    def test_edit(self, login, club_admin, club, template):
        entry = StartingEquipmentLevelCoins.objects.create(template=template, level=3, coins_cp=900)
        c = login(club_admin)
        data = {"level": "5", "coins_cp": "2500"}
        r = c.post(url("level_coins_edit", club, template.pk, entry.pk), data)
        assert r.status_code == 302
        entry.refresh_from_db()
        assert entry.level == 5 and entry.coins_cp == 2500

    def test_delete(self, login, club_admin, club, template):
        entry = StartingEquipmentLevelCoins.objects.create(template=template, level=3, coins_cp=900)
        c = login(club_admin)
        r = c.post(url("level_coins_delete", club, template.pk, entry.pk))
        assert r.status_code == 302
        assert not StartingEquipmentLevelCoins.objects.filter(pk=entry.pk).exists()


# ---------------------------------------------------------------------------
# Magic entitlements
# ---------------------------------------------------------------------------


class TestMagicEntitlement:
    def test_list(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("magic_entitlement_list", club, template.pk))
        assert r.status_code == 200

    def test_create(self, login, club_admin, club, template):
        c = login(club_admin)
        data = {"band": "5-10", "rarity": "uncommon", "count": "2"}
        r = c.post(url("magic_entitlement_create", club, template.pk), data)
        assert r.status_code == 302
        ent = MagicEntitlement.objects.get(
            template=template, min_level=5, max_level=10, rarity="uncommon"
        )
        assert ent.count == 2

    def test_create_duplicate_band_rarity_refused(self, login, club_admin, club, template):
        # Create first entry
        MagicEntitlement.objects.create(
            template=template, min_level=2, max_level=4, rarity="common", count=1
        )
        c = login(club_admin)
        data = {"band": "2-4", "rarity": "common", "count": "2"}
        r = c.post(url("magic_entitlement_create", club, template.pk), data)
        assert r.status_code == 200
        form = r.context["form"]
        assert "rarity" in form.errors
        assert "already has" in form.errors["rarity"][0]
        assert MagicEntitlement.objects.filter(template=template).count() == 1

    def test_edit(self, login, club_admin, club, template):
        entry = MagicEntitlement.objects.create(
            template=template, min_level=5, max_level=10, rarity="uncommon", count=1
        )
        c = login(club_admin)
        data = {"band": "11-16", "rarity": "rare", "count": "3"}
        r = c.post(url("magic_entitlement_edit", club, template.pk, entry.pk), data)
        assert r.status_code == 302
        entry.refresh_from_db()
        assert entry.min_level == 11
        assert entry.max_level == 16
        assert entry.rarity == "rare"
        assert entry.count == 3

    def test_delete(self, login, club_admin, club, template):
        entry = MagicEntitlement.objects.create(
            template=template, min_level=5, max_level=10, rarity="uncommon", count=1
        )
        c = login(club_admin)
        r = c.post(url("magic_entitlement_delete", club, template.pk, entry.pk))
        assert r.status_code == 302
        assert not MagicEntitlement.objects.filter(pk=entry.pk).exists()

    def test_form_renders_band_and_rarity(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("magic_entitlement_create", club, template.pk))
        assert r.status_code == 200
        html = r.content.decode()
        assert "Level band" in html
        assert "2–4" in html or "2-4" in html
        assert "Common" in html
        assert "Uncommon" in html
        assert "Rare" in html
        assert "Very rare" in html
        assert "Legendary" not in html

    def test_legendary_not_in_choices(self, login, club_admin, club, template):
        c = login(club_admin)
        r = c.get(url("magic_entitlement_create", club, template.pk))
        assert r.status_code == 200
        form = r.context["form"]
        rarity_choices = dict(form.fields["rarity"].choices)
        assert "legendary" not in rarity_choices

    def test_same_band_different_rarity_allowed(self, login, club_admin, club, template):
        # Create common entry for 2-4
        MagicEntitlement.objects.create(
            template=template, min_level=2, max_level=4, rarity="common", count=1
        )
        c = login(club_admin)
        # Try to create uncommon for same band - should be allowed
        data = {"band": "2-4", "rarity": "uncommon", "count": "1"}
        r = c.post(url("magic_entitlement_create", club, template.pk), data)
        assert r.status_code == 302
        qs = MagicEntitlement.objects.filter(template=template, min_level=2, max_level=4)
        assert qs.count() == 2

    def test_edit_without_changes_not_duplicate(self, login, club_admin, club, template):
        entry = MagicEntitlement.objects.create(
            template=template, min_level=5, max_level=10, rarity="uncommon", count=1
        )
        c = login(club_admin)
        # Edit with same data - should not be a duplicate error
        data = {"band": "5-10", "rarity": "uncommon", "count": "1"}
        r = c.post(url("magic_entitlement_edit", club, template.pk, entry.pk), data)
        assert r.status_code == 302
        entry.refresh_from_db()
        assert entry.count == 1


# ---------------------------------------------------------------------------
# Permissions: non-admin users get 403 on every entry page
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        "class_entry_list",
        "class_entry_create",
        "background_entry_list",
        "background_entry_create",
        "level_coins_list",
        "level_coins_create",
        "magic_entitlement_list",
        "magic_entitlement_create",
    ],
)
def test_non_admin_get_403(request, login, club, template, name):
    c = login(request.getfixturevalue("player"))
    assert c.get(url(name, club, template.pk)).status_code == 403


@pytest.mark.parametrize(
    "name",
    [
        "class_entry_create",
        "background_entry_create",
        "level_coins_create",
        "magic_entitlement_create",
    ],
)
def test_non_admin_post_403(request, login, club, template, name):
    c = login(request.getfixturevalue("player"))
    assert c.post(url(name, club, template.pk), {}).status_code == 403


# ---------------------------------------------------------------------------
# Cross-club isolation: another club's template/entry is 404
# ---------------------------------------------------------------------------


def test_cross_club_404(login, club_admin, club, other_club):
    from starting_equipment.models import StartingEquipmentTemplate

    foreign = StartingEquipmentTemplate.objects.create(
        club=other_club, name="Foreign", is_active=True
    )
    c = login(club_admin)
    for name in (
        "class_entry_list",
        "class_entry_create",
        "background_entry_list",
        "level_coins_list",
        "magic_entitlement_list",
    ):
        assert c.get(url(name, club, foreign.pk)).status_code == 404
    # An entry belonging to another club's template is 404 too.
    foreign_class = CharacterClass.objects.create(club=other_club, name="Foreign Fighter")
    entry = StartingEquipmentClassEntry.objects.create(
        template=foreign,
        class_option=foreign_class,
        min_level=1,
        max_level=20,
        coins_cp=50,
    )
    assert c.get(url("class_entry_edit", club, foreign.pk, entry.pk)).status_code == 404
    assert c.post(url("class_entry_delete", club, foreign.pk, entry.pk)).status_code == 404


# ---------------------------------------------------------------------------
# select_related behaviour
# ---------------------------------------------------------------------------


class TestEntryListSelectRelated:
    """Test that select_related is called correctly based on the view's tuple."""

    def test_level_coins_list_select_related_no_warning(self, login, club_admin, club, template):
        """level_coins_list must select_related('coin_bag') with no warning."""
        import warnings

        c = login(club_admin)
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("error")
            r = c.get(url("level_coins_list", club, template.pk))
        assert r.status_code == 200

    def test_level_coins_list_selects_related_coin_bag(
        self, login, club_admin, club, template, monkeypatch
    ):
        """level_coins_list must call select_related('coin_bag')."""
        from django.db.models import QuerySet

        calls = []
        original = QuerySet.select_related

        def wrapper(self, *args, **kwargs):
            calls.append(args)
            return original(self, *args, **kwargs)

        monkeypatch.setattr(QuerySet, "select_related", wrapper)

        c = login(club_admin)
        c.get(url("level_coins_list", club, template.pk))
        assert ("coin_bag",) in calls, f"select_related('coin_bag') not called, got {calls}"

        calls.clear()
        c.get(url("class_entry_list", club, template.pk))
        found = any(a == ("class_option",) for a in calls)
        assert found, f"select_related('class_option') not called, got {calls}"

    def test_magic_entitlement_list_uses_no_select_related(
        self, login, club_admin, club, template, monkeypatch
    ):
        """MagicEntitlementListView must NOT call select_related (orders in Python)."""
        from django.db.models import QuerySet

        calls = []
        original = QuerySet.select_related

        def wrapper(self, *args, **kwargs):
            if args != ("class_option", "owner"):  # the character selector's own call
                calls.append(args)
            return original(self, *args, **kwargs)

        monkeypatch.setattr(QuerySet, "select_related", wrapper)

        c = login(club_admin)
        c.get(url("magic_entitlement_list", club, template.pk))
        # Should not call select_related at all
        assert not calls, f"select_related called unexpectedly: {calls}"


# ---------------------------------------------------------------------------
# Line formset: round trip, delete, add
# ---------------------------------------------------------------------------


class _FormParser(HTMLParser):
    """Collect what a browser would submit, skipping ``<template>`` content."""

    def __init__(self):
        super().__init__()
        self.data = {}
        self.names = set()
        self.labels = set()
        self._template = 0
        self._select = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "template":
            self._template += 1
        if self._template:
            return
        if tag == "label" and a.get("for"):
            self.labels.add(a["for"])
        name = a.get("name")
        if tag == "input" and name:
            self.names.add(name)
            kind = a.get("type", "text")
            if kind in ("checkbox", "radio"):
                if "checked" in a:
                    self.data[name] = a.get("value", "on")
            elif kind != "submit":
                self.data[name] = a.get("value", "")
        elif tag == "select" and name:
            self.names.add(name)
            self._select = name
        elif tag == "option" and self._select and "selected" in a:
            self.data[self._select] = a.get("value", "")

    def handle_endtag(self, tag):
        if tag == "template":
            self._template -= 1
        if tag == "select":
            self._select = None


def _rendered(response):
    parser = _FormParser()
    parser.feed(response.content.decode())
    return parser


@pytest.fixture
def two_line_entry(class_entry, class_line, class_line_choice):
    return class_entry


@pytest.mark.story("U103")
class TestClassLineFormset:
    @pytest.mark.parametrize("htmx", [False, True])
    def test_form_renders_controls(self, login, club_admin, club, template, two_line_entry, htmx):
        c = login(club_admin)
        headers = {"HTTP_HX_REQUEST": "true"} if htmx else {}
        r = c.get(url("class_entry_edit", club, template.pk, two_line_entry.pk), **headers)
        page = _rendered(r)
        for field in ("id", "is_choice", "quantity", "choice_group", "DELETE"):
            assert f"lines-0-{field}" in page.names
        assert "id_lines-0-is_choice" in page.labels
        assert "id_lines-0-quantity" in page.labels
        assert "id_lines-0-choice_group" in page.labels
        assert 'id="add-line"' in r.content.decode()

    @pytest.mark.parametrize("htmx", [False, True])
    def test_save_unchanged_keeps_lines(
        self, login, club_admin, club, template, two_line_entry, class_line_choice, htmx
    ):
        c = login(club_admin)
        headers = {"HTTP_HX_REQUEST": "true"} if htmx else {}
        target = url("class_entry_edit", club, template.pk, two_line_entry.pk)
        before = list(two_line_entry.lines.order_by("pk").values())
        data = _rendered(c.get(target, **headers)).data
        r = c.post(target, data, **headers)
        assert r.status_code == (204 if htmx else 302)
        assert list(two_line_entry.lines.order_by("pk").values()) == before
        class_line_choice.refresh_from_db()
        assert class_line_choice.is_choice and class_line_choice.choice_group == "armor"

    def test_create_with_choice_group(self, login, club_admin, club, template, class_item):
        c = login(club_admin)
        fighter = CharacterClass.objects.get(club=club, name="Paladin")
        data = {
            "class_option": str(fighter.pk),
            "min_level": 1,
            "max_level": 20,
            "coins_cp": 0,
            "lines-TOTAL_FORMS": "2",
            "lines-INITIAL_FORMS": "0",
            "lines-MIN_NUM_FORMS": "0",
            "lines-MAX_NUM_FORMS": "1000",
        }
        for i in range(2):
            data.update(
                {
                    f"lines-{i}-item": str(class_item.pk),
                    f"lines-{i}-quantity": "1",
                    f"lines-{i}-is_choice": "on",
                    f"lines-{i}-choice_group": "weapon",
                }
            )
        assert c.post(url("class_entry_create", club, template.pk), data).status_code == 302
        entry = StartingEquipmentClassEntry.objects.get(template=template, class_option=fighter)
        assert entry.lines.filter(is_choice=True, choice_group="weapon").count() == 2

    def test_remove_saved_line(
        self, login, club_admin, club, template, two_line_entry, class_line, class_line_choice
    ):
        c = login(club_admin)
        target = url("class_entry_edit", club, template.pk, two_line_entry.pk)
        data = _rendered(c.get(target)).data
        index = 0 if data["lines-0-id"] == str(class_line.pk) else 1
        data[f"lines-{index}-DELETE"] = "on"
        assert c.post(target, data).status_code == 302
        assert list(two_line_entry.lines.values_list("pk", flat=True)) == [class_line_choice.pk]
        class_line_choice.refresh_from_db()
        assert class_line_choice.is_choice and class_line_choice.choice_group == "armor"

    def test_add_more_than_three_lines(self, login, club_admin, club, template, class_entry):
        from items.models import Item

        items = [Item.objects.create(club=club, name=f"Gear {i}", value_cp=1) for i in range(5)]
        c = login(club_admin)
        target = url("class_entry_edit", club, template.pk, class_entry.pk)
        data = _rendered(c.get(target)).data
        data["lines-TOTAL_FORMS"] = "5"
        for i, item in enumerate(items):
            data[f"lines-{i}-item"] = str(item.pk)
            data[f"lines-{i}-quantity"] = "1"
        assert c.post(target, data).status_code == 302
        assert class_entry.lines.count() == 5

    def test_invalid_create_keeps_typed_lines(self, login, club_admin, club, template, class_item):
        c = login(club_admin)
        data = {
            "class_option": "",
            "min_level": 1,
            "max_level": 20,
            "coins_cp": 0,
            "lines-TOTAL_FORMS": "1",
            "lines-INITIAL_FORMS": "0",
            "lines-MIN_NUM_FORMS": "0",
            "lines-MAX_NUM_FORMS": "1000",
            "lines-0-item": str(class_item.pk),
            "lines-0-quantity": "4",
            "lines-0-is_choice": "on",
            "lines-0-choice_group": "kept",
        }
        r = c.post(url("class_entry_create", club, template.pk), data)
        assert r.status_code == 200
        page = _rendered(r)
        assert page.data["lines-0-choice_group"] == "kept"
        assert page.data["lines-0-is_choice"] == "on"


@pytest.mark.story("U104")
def test_background_line_round_trip(login, club_admin, club, template, bg_entry, bg_item):
    from starting_equipment.models import StartingEquipmentBackgroundLine

    line = StartingEquipmentBackgroundLine.objects.create(
        background_entry=bg_entry, item=bg_item, quantity=2, is_choice=True, choice_group="tool"
    )
    c = login(club_admin)
    target = url("background_entry_edit", club, template.pk, bg_entry.pk)
    r = c.get(target)
    assert 'id="add-line"' in r.content.decode()
    assert c.post(target, _rendered(r).data).status_code == 302
    line.refresh_from_db()
    assert (line.quantity, line.is_choice, line.choice_group) == (2, True, "tool")
