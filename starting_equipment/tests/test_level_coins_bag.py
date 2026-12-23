"""Tests for picking a coin bag on a level row: form, views, admin."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from items.models import Item
from ledger.tests.helpers import coin_plain
from starting_equipment.forms import LevelCoinsForm
from starting_equipment.models import StartingEquipmentLevelCoins

pytestmark = [pytest.mark.django_db]


def url(name, club, template_pk=None, pk=None):
    args = [club.slug]
    if template_pk is not None:
        args.append(template_pk)
    if pk is not None:
        args.append(pk)
    return reverse(f"starting_equipment:{name}", args=args)


# ---------------------------------------------------------------------------
# Form validation
# ---------------------------------------------------------------------------


class TestLevelCoinsForm:
    def test_neither_coins_nor_bag_is_invalid(self, club, template):
        form = LevelCoinsForm(
            data={"level": "3", "coins_cp": ""},
            club=club,
            template=template,
        )
        assert not form.is_valid()
        assert "Enter coins above 0 or pick a coin bag." in form.non_field_errors()

    def test_bag_only_is_valid_with_coins_cp_zero(self, club, template, coin_bag_items):
        form = LevelCoinsForm(
            data={
                "level": "3",
                "coins_cp": "",
                "coin_bag": str(coin_bag_items["Coin Bag (Levels 2-4)"].pk),
            },
            club=club,
            template=template,
        )
        assert form.is_valid(), form.errors
        entry = form.save(commit=False)
        entry.template = template
        entry.save()
        assert entry.coins_cp == 0
        assert entry.coin_bag == coin_bag_items["Coin Bag (Levels 2-4)"]

    def test_coins_only_is_valid(self, club, template):
        form = LevelCoinsForm(data={"level": "3", "coins_cp": "900"}, club=club, template=template)
        assert form.is_valid(), form.errors

    def test_both_coins_and_bag_is_valid(self, club, template, coin_bag_items):
        form = LevelCoinsForm(
            data={
                "level": "3",
                "coins_cp": "500",
                "coin_bag": str(coin_bag_items["Coin Bag (Levels 2-4)"].pk),
            },
            club=club,
            template=template,
        )
        assert form.is_valid(), form.errors

    def test_other_clubs_bag_is_invalid(self, club, other_club, template):
        other_bag = Item.objects.create(
            club=other_club,
            name="Foreign Coin Bag",
            value_cp=0,
            is_container=True,
            coins_min_cp=1000,
            coins_max_cp=2000,
        )
        form = LevelCoinsForm(
            data={"level": "3", "coins_cp": "", "coin_bag": str(other_bag.pk)},
            club=club,
            template=template,
        )
        assert not form.is_valid()
        assert "coin_bag" in form.errors

    def test_non_bag_item_is_invalid(self, club, template):
        plain_item = Item.objects.create(club=club, name="Rope", value_cp=100, is_container=False)
        form = LevelCoinsForm(
            data={"level": "3", "coins_cp": "", "coin_bag": str(plain_item.pk)},
            club=club,
            template=template,
        )
        assert not form.is_valid()
        assert "coin_bag" in form.errors

    def test_retired_bag_rejected_on_new(self, club, template):
        retired_bag = Item.objects.create(
            club=club,
            name="Retired Coin Bag",
            value_cp=0,
            is_container=True,
            coins_min_cp=1000,
            coins_max_cp=2000,
            retired=True,
        )
        form = LevelCoinsForm(
            data={"level": "3", "coins_cp": "", "coin_bag": str(retired_bag.pk)},
            club=club,
            template=template,
        )
        assert not form.is_valid()
        assert "coin_bag" in form.errors

    def test_retired_bag_kept_on_edit(self, club, template, coin_bag_items):
        retired_bag = Item.objects.create(
            club=club,
            name="Retired Coin Bag",
            value_cp=0,
            is_container=True,
            coins_min_cp=1000,
            coins_max_cp=2000,
            retired=True,
        )
        entry = StartingEquipmentLevelCoins.objects.create(
            template=template, level=3, coins_cp=0, coin_bag=retired_bag
        )
        form = LevelCoinsForm(
            data={"level": "3", "coins_cp": "", "coin_bag": str(retired_bag.pk)},
            instance=entry,
            club=club,
            template=template,
        )
        assert form.is_valid(), form.errors

    def test_blank_coins_with_bag_saves_zero(self, club, template, coin_bag_items):
        form = LevelCoinsForm(
            data={
                "level": "5",
                "coins_cp": "",
                "coin_bag": str(coin_bag_items["Coin Bag (Levels 5-10)"].pk),
            },
            club=club,
            template=template,
        )
        assert form.is_valid(), form.errors
        entry = form.save(commit=False)
        entry.template = template
        entry.save()
        assert entry.coins_cp == 0

    def test_model_clean_rejects_other_club_bag(self, club, other_club, template):
        club_bag = Item.objects.create(
            club=club,
            name="Club Bag",
            value_cp=0,
            is_container=True,
            coins_min_cp=1000,
            coins_max_cp=2000,
        )
        other_bag = Item.objects.create(
            club=other_club,
            name="Foreign Bag",
            value_cp=0,
            is_container=True,
            coins_min_cp=1000,
            coins_max_cp=2000,
        )
        row = StartingEquipmentLevelCoins(
            template=template, level=3, coins_cp=0, coin_bag=other_bag
        )
        with pytest.raises(ValidationError):
            row.full_clean()

        # Same-club bag is fine
        row.coin_bag = club_bag
        row.full_clean()  # should not raise


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------


class TestLevelCoinsViews:
    def test_create_with_bag(self, login, club_admin, club, template, coin_bag_items):
        c = login(club_admin)
        bag = coin_bag_items["Coin Bag (Levels 2-4)"]
        data = {
            "level": "3",
            "coins_cp": "",
            "coin_bag": str(bag.pk),
        }
        r = c.post(url("level_coins_create", club, template.pk), data)
        assert r.status_code == 302
        entry = StartingEquipmentLevelCoins.objects.get(template=template, level=3)
        assert entry.coins_cp == 0
        assert entry.coin_bag == bag

    def test_edit_with_bag(self, login, club_admin, club, template, coin_bag_items):
        entry = StartingEquipmentLevelCoins.objects.create(template=template, level=3, coins_cp=900)
        c = login(club_admin)
        bag = coin_bag_items["Coin Bag (Levels 2-4)"]
        data = {
            "level": "3",
            "coins_cp": "",
            "coin_bag": str(bag.pk),
        }
        r = c.post(url("level_coins_edit", club, template.pk, entry.pk), data)
        assert r.status_code == 302
        entry.refresh_from_db()
        assert entry.coins_cp == 0
        assert entry.coin_bag == bag

    def test_list_shows_bag_name_and_range(self, login, club_admin, club, template, coin_bag_items):
        bag = coin_bag_items["Coin Bag (Levels 2-4)"]
        StartingEquipmentLevelCoins.objects.create(
            template=template, level=2, coins_cp=0, coin_bag=bag
        )
        StartingEquipmentLevelCoins.objects.create(template=template, level=5, coins_cp=5000)
        c = login(club_admin)
        r = c.get(url("level_coins_list", club, template.pk))
        assert r.status_code == 200
        html = r.content.decode()
        assert "Coin Bag (Levels 2-4)" in html
        assert "100 gp to 250 gp" in html
        assert "5000" in html

    def test_detail_shows_bag_beside_flat_coins_and_bag_only_row(
        self, login, club_admin, club, template, coin_bag_items
    ):
        bag_2_4 = coin_bag_items["Coin Bag (Levels 2-4)"]
        bag_5_10 = coin_bag_items["Coin Bag (Levels 5-10)"]
        StartingEquipmentLevelCoins.objects.create(
            template=template, level=2, coins_cp=1000, coin_bag=bag_2_4
        )
        StartingEquipmentLevelCoins.objects.create(
            template=template, level=5, coins_cp=0, coin_bag=bag_5_10
        )
        c = login(club_admin)
        r = c.get(reverse("starting_equipment:template_detail", args=[club.slug, template.pk]))
        assert r.status_code == 200
        html = coin_plain(r.content.decode())
        # Flat coins beside the bag
        assert "10 gp" in html
        assert "Coin Bag (Levels 2-4)" in html
        assert "100 gp to 250 gp" in html
        # Bag-only row (coins show as an em dash)
        assert "Coin Bag (Levels 5-10)" in html
        assert "525 gp to 750 gp" in html


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------


class TestLevelCoinsAdmin:
    def test_add_and_change_forms_200(self, site_admin, login, club, template):
        c = login(site_admin)
        from starting_equipment.models import StartingEquipmentLevelCoins

        row = StartingEquipmentLevelCoins.objects.create(template=template, level=3, coins_cp=900)
        assert (
            c.get(reverse("admin:starting_equipment_startingequipmentlevelcoins_add")).status_code
            == 200
        )
        assert (
            c.get(
                reverse(
                    "admin:starting_equipment_startingequipmentlevelcoins_change", args=[row.pk]
                )
            ).status_code
            == 200
        )

    def test_inline_validation_rejects_neither(self, site_admin, login, club, template):
        c = login(site_admin)
        change_url = reverse(
            "admin:starting_equipment_startingequipmenttemplate_change", args=[template.pk]
        )
        data = {
            "name": template.name,
            "description": template.description,
            "is_active": "on",
            "class_entries-TOTAL_FORMS": "0",
            "class_entries-INITIAL_FORMS": "0",
            "class_entries-MIN_NUM_FORMS": "0",
            "class_entries-MAX_NUM_FORMS": "1000",
            "background_entries-TOTAL_FORMS": "0",
            "background_entries-INITIAL_FORMS": "0",
            "background_entries-MIN_NUM_FORMS": "0",
            "background_entries-MAX_NUM_FORMS": "1000",
            "level_coins-TOTAL_FORMS": "1",
            "level_coins-INITIAL_FORMS": "0",
            "level_coins-MIN_NUM_FORMS": "0",
            "level_coins-MAX_NUM_FORMS": "1000",
            "level_coins-0-level": "3",
            "level_coins-0-coins_cp": "",
            "level_coins-0-coin_bag": "",
        }
        r = c.post(change_url, data)
        assert r.status_code == 200
        assert "Enter coins above 0 or pick a coin bag." in r.content.decode()
