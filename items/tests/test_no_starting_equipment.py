"""Tests for the no_starting_equipment flag on items (U193)."""

from django import forms
from django.test import TestCase
from django.urls import reverse

from accounts.models import Club, Membership, User
from items.forms import ItemForm
from items.models import Item


def _create_admin_user(club):
    user = User.objects.create_user("admin@example.com", password="pass", display_name="Admin")
    user.is_staff = True
    user.save()
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return user


class TestNoStartingEquipmentForm(TestCase):
    """Test the ItemForm includes the no_starting_equipment field."""

    def setUp(self):
        self.club = Club.objects.create(name="Test Club", slug="test-club")
        _create_admin_user(self.club)

    def test_form_has_field(self):
        """ItemForm has the no_starting_equipment field."""
        form = ItemForm(club=self.club)
        self.assertIn("no_starting_equipment", form.fields)
        field = form.fields["no_starting_equipment"]
        self.assertIsInstance(field, forms.BooleanField)
        self.assertFalse(field.required)
        self.assertEqual(field.label, "Not allowed as starting equipment")
        self.assertEqual(
            field.help_text, "Players cannot pick this item as a magic starting item."
        )

    def test_form_default_off(self):
        """Field defaults to False (off by default)."""
        form = ItemForm(club=self.club)
        self.assertFalse(form.initial.get("no_starting_equipment", False))

    def test_form_save_with_checked(self):
        """Checking the box saves True."""
        form = ItemForm(
            club=self.club,
            data={
                "name": "Test Item",
                "value": 100,
                "rarity": "common",
                "no_starting_equipment": True,
            },
        )
        self.assertTrue(form.is_valid(), form.errors)
        item = form.save()
        self.assertTrue(item.no_starting_equipment)

    def test_form_save_without_checked(self):
        """Not checking the box saves False."""
        form = ItemForm(
            club=self.club,
            data={
                "name": "Test Item",
                "value": 100,
                "rarity": "common",
            },
        )
        self.assertTrue(form.is_valid(), form.errors)
        item = form.save()
        self.assertFalse(item.no_starting_equipment)

    def test_edit_form_shows_initial_value(self):
        """Edit form shows the item's current flag value."""
        item = Item.objects.create(
            club=self.club, name="Test Item", value_cp=100, no_starting_equipment=True
        )
        form = ItemForm(club=self.club, instance=item)
        self.assertTrue(form.initial["no_starting_equipment"])

    def test_admin_form_has_field(self):
        """Admin form includes the field."""
        from items.admin import ItemAdminForm

        form = ItemAdminForm()
        self.assertIn("no_starting_equipment", form.fields)


class TestNoStartingEquipmentDetail(TestCase):
    """Test the item detail partial and catalogue badge."""

    def setUp(self):
        self.club = Club.objects.create(name="Test Club", slug="test-club")
        user = _create_admin_user(self.club)
        self.client.force_login(user)

    def test_detail_shows_not_allowed_when_true(self):
        """Detail shows 'Not allowed' when flag is True."""
        item = Item.objects.create(
            club=self.club, name="Cursed Amulet", value_cp=100, no_starting_equipment=True
        )
        url = reverse("items:detail", args=[self.club.slug, item.pk])
        resp = self.client.get(url)
        self.assertContains(resp, "Not allowed")

    def test_detail_does_not_show_when_false(self):
        """Detail does not show the row when flag is False."""
        item = Item.objects.create(
            club=self.club, name="Normal Item", value_cp=100, no_starting_equipment=False
        )
        url = reverse("items:detail", args=[self.club.slug, item.pk])
        resp = self.client.get(url)
        self.assertNotContains(resp, "Not allowed")

    def test_catalogue_shows_badge_when_true(self):
        """Catalogue shows 'Not starting equipment' badge when flag is True."""
        Item.objects.create(
            club=self.club, name="Cursed Amulet", value_cp=100, no_starting_equipment=True
        )
        url = reverse("items:index", args=[self.club.slug])
        resp = self.client.get(url)
        self.assertContains(resp, "Not starting equipment")

    def test_catalogue_does_not_show_badge_when_false(self):
        """Catalogue does not show badge when flag is False."""
        Item.objects.create(
            club=self.club, name="Normal Item", value_cp=100, no_starting_equipment=False
        )
        url = reverse("items:index", args=[self.club.slug])
        resp = self.client.get(url)
        self.assertNotContains(resp, "Not starting equipment")


class TestNoStartingEquipmentDemo(TestCase):
    """Test the demo seeding sets the flag correctly."""

    def setUp(self):
        self.club = Club.objects.create(name="Test Club", slug="test-club")

    def test_moonstone_has_flag(self):
        """Moonstone amulet is flagged as not allowed."""
        from items.demo import NO_STARTING_EQUIPMENT, seed

        seed(self.club)
        item = Item.objects.get(club=self.club, name="Moonstone amulet")
        self.assertTrue(item.no_starting_equipment)
        self.assertIn("Moonstone amulet", NO_STARTING_EQUIPMENT)

    def test_other_items_not_flagged(self):
        """Other demo items are not flagged."""
        from items.demo import seed

        seed(self.club)
        rope = Item.objects.get(club=self.club, name="Rope")
        self.assertFalse(rope.no_starting_equipment)

    def test_re_seed_preserves_admin_edit(self):
        """Re-running seed does not overwrite admin-set flag."""
        from items.demo import seed

        seed(self.club)
        item = Item.objects.get(club=self.club, name="Moonstone amulet")
        # Admin unsets it
        item.no_starting_equipment = False
        item.save()
        # Re-seed
        seed(self.club)
        item.refresh_from_db()
        # Admin edit should survive
        self.assertFalse(item.no_starting_equipment)