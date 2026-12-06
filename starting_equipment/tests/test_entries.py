"""Tests for starting equipment entry management views."""

import pytest
from django.urls import reverse

from character_options.models import CharacterClass
from starting_equipment.models import (
    MagicEntitlement,
    MagicItemStartingOption,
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
        assert MagicEntitlement.objects.filter(template=template, min_level=2, max_level=4).count() == 2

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

    def test_empty_select_related_emits_no_warning(self, login, club_admin, club, template):
        """A view with empty select_related must not call select_related() with no args."""
        import warnings

        c = login(club_admin)
        # level_coins_list is the only view left with an empty select_related tuple
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("error")
            r = c.get(url("level_coins_list", club, template.pk))
        assert r.status_code == 200
        # On Django 6.1 this would raise a RemovedInDjango2028Warning if
        # select_related() were called with no arguments. On 5.2 the warning
        # does not exist, so we also check the call signature below.

    def test_empty_select_related_does_not_call_select_related(
        self, login, club_admin, club, template, monkeypatch
    ):
        """select_related() must not be called when the tuple is empty."""
        from django.db.models import QuerySet

        calls = []
        original = QuerySet.select_related

        def wrapper(self, *args, **kwargs):
            calls.append(args)
            return original(self, *args, **kwargs)

        monkeypatch.setattr(QuerySet, "select_related", wrapper)

        c = login(club_admin)
        # View with empty tuple: must not call select_related at all
        c.get(url("level_coins_list", club, template.pk))
        empty_calls = [a for a in calls if len(a) == 0]
        assert not empty_calls, f"select_related() called with empty args: {empty_calls}"

        # View with non-empty tuple: must be called with the expected args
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
            calls.append(args)
            return original(self, *args, **kwargs)

        monkeypatch.setattr(QuerySet, "select_related", wrapper)

        c = login(club_admin)
        c.get(url("magic_entitlement_list", club, template.pk))
        # Should not call select_related at all
        assert not calls, f"select_related called unexpectedly: {calls}"