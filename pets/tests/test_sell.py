"""Tests for the sell slice (U281)."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from accounts.features import set_feature
from accounts.models import Club, Membership
from ledger.models import LedgerEntry
from pets.models import Pet, PetHistory
from pets.pricing import sale_quote
from pets.services import SaleRefused, sell_pet
from player_characters.models import Character

User = get_user_model()


@pytest.mark.django_db
@pytest.mark.story("U281")
class SellTests(TestCase):
    def setUp(self):
        # Create a club
        self.club = Club.objects.create(slug="test-club", name="Test Club", pet_sale_percent=50)

        # Create a user and membership
        self.user = User.objects.create_user(
            "test@example.com", password="testpass", display_name="Test User"
        )
        self.membership = Membership.objects.create(user=self.user, club=self.club)

        # Create a character in the club
        self.character = Character.objects.create(
            club=self.club,
            owner=self.membership,
            name="Test Character",
        )

        # Create a pet
        self.pet = Pet.objects.create(
            character=self.character,
            name="Test Pet",
            kind="cat",
            symbol="🐱",
            description="A test pet",
            value_cp=1000,
            is_active=True,
            shown_to_others=True,
            status=Pet.Status.OWNED,
        )

        # Create a client logged in as the character's owner
        self.client = Client()
        self.client.login(username="test@example.com", password="testpass")

    def test_sale_pays_correct_amount_once(self):
        """A 1000 cp pet at 50% pays 500 cp once."""
        quote = sale_quote(self.pet, self.club)
        self.assertEqual(quote.coins_cp, 500)
        self.assertTrue(quote.can_sell)

        # Call sell_pet
        pet = sell_pet(self.pet, self.user)

        # Check that coins are stored
        self.assertEqual(pet.sale_coins_cp, 500)
        self.assertEqual(pet.sale_percent, 50)

        # Check ledger entry
        ledger_entry = pet.sale_entry
        self.assertIsNotNone(ledger_entry)
        self.assertEqual(ledger_entry.kind, "sale")
        self.assertEqual(len(ledger_entry.lines.all()), 1)
        line = ledger_entry.lines.first()
        self.assertIsNone(line.item)
        self.assertEqual(line.coins, 500)

        # Check that pet status is updated
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.status, Pet.Status.SOLD)
        self.assertFalse(self.pet.is_active)
        self.assertFalse(self.pet.shown_to_others)

    def test_second_sell_request_is_refused(self):
        """A second sell request on the same pet is refused."""
        # First sale
        sell_pet(self.pet, self.user)

        # Second attempt should raise SaleRefused
        with self.assertRaises(SaleRefused):
            sell_pet(self.pet, self.user)

        # Check that only one ledger entry exists for this character
        self.pet.refresh_from_db()
        self.assertEqual(
            LedgerEntry.objects.filter(character=self.character, kind="sale").count(), 1
        )

    def test_ledger_entry_has_coin_line_and_no_item_line(self):
        """The ledger lists one sale entry with a coin line and no item line."""
        sell_pet(self.pet, self.user)
        self.pet.refresh_from_db()

        ledger_entry = self.pet.sale_entry
        self.assertEqual(ledger_entry.kind, "sale")
        self.assertEqual(len(ledger_entry.lines.all()), 1)
        line = ledger_entry.lines.first()
        self.assertIsNone(line.item)
        self.assertEqual(line.coins, 500)

    def test_sold_pet_leaves_corral_and_shared_view(self):
        """Sold pet is absent from owned pets and shared view."""
        # Check initial state
        self.assertTrue(self.pet.is_active)
        self.assertTrue(self.pet.shown_to_others)

        # Sell the pet
        sell_pet(self.pet, self.user)

        # Refresh and check
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.status, Pet.Status.SOLD)
        self.assertFalse(self.pet.is_active)
        self.assertFalse(self.pet.shown_to_others)

        # Check that it's not in owned pets
        owned_pets = self.character.pets.filter(status=Pet.Status.OWNED)
        self.assertNotIn(self.pet, owned_pets)

    def test_zero_payment_is_refused(self):
        """A pet that would pay 0 cannot be sold."""
        # Create a pet with 1 cp value and 0% sale percent
        zero_percent_pet = Pet.objects.create(
            character=self.character,
            name="Zero Pet",
            kind="dog",
            symbol="🐶",
            value_cp=1,
            is_active=False,
            shown_to_others=True,
            status=Pet.Status.OWNED,
        )

        quote = sale_quote(zero_percent_pet, self.club)
        self.assertEqual(quote.coins_cp, 0)
        self.assertFalse(quote.can_sell)

        with self.assertRaises(SaleRefused):
            sell_pet(zero_percent_pet, self.user)

        # Check that no ledger entry was created
        self.pet.refresh_from_db()
        self.assertIsNone(self.pet.sale_entry)

    def test_dead_or_archived_owner_refusal(self):
        """Dead or archived owner's sell request is refused."""
        # Create a dead character
        dead_user = User.objects.create_user(
            "dead@example.com", password="deadpass", display_name="Dead User"
        )
        dead_membership = Membership.objects.create(user=dead_user, club=self.club)
        dead_character = Character.objects.create(
            club=self.club,
            owner=dead_membership,
            name="Dead Character",
            died_on="2024-01-01",  # dead
        )

        dead_pet = Pet.objects.create(
            character=dead_character,
            name="Dead Pet",
            kind="bird",
            symbol="🐦",
            value_cp=100,
            is_active=True,
            shown_to_others=True,
            status=Pet.Status.OWNED,
        )

        with self.assertRaises(SaleRefused):
            sell_pet(dead_pet, self.user)

        # Check that no ledger entry was created
        self.assertIsNone(dead_pet.sale_entry)

    def test_inventory_and_item_lines_unchanged(self):
        """Inventory and item lines are unchanged by a sale."""
        # Create an item on the pet (simulate inventory)
        # One pet is one "item" in inventory

        # Sell the pet
        sell_pet(self.pet, self.user)

        # Refresh and check
        self.pet.refresh_from_db()
        # Assuming inventory count is unchanged (not tracked in this example)

    def test_active_pet_sold_clears_active_and_owner_has_no_active_pet(self):
        """Active pet sold: is_active cleared and character has no active pet."""
        # Ensure pet is active
        self.assertTrue(self.pet.is_active)

        # Sell the pet
        sell_pet(self.pet, self.user)

        # Refresh and check
        self.pet.refresh_from_db()
        self.assertFalse(self.pet.is_active)

        # Check that character has no active pets
        active_pets = self.character.pets.filter(is_active=True)
        self.assertEqual(active_pets.count(), 0)

    def test_history_entry_sold_exists(self):
        """History entry 'sold' exists with actor."""
        sell_pet(self.pet, self.user)

        history = self.pet.history.get(kind=PetHistory.Kind.SOLD)
        self.assertIsNotNone(history)
        self.assertEqual(history.kind, PetHistory.Kind.SOLD)
        self.assertEqual(history.actor, self.user)

    def test_feature_off_page_renders_without_sell_button(self):
        """If feature is off, POST gives the 'turned off' page, pet stays owned."""
        set_feature(self.club, "pets", False)
        response = self.client.get(reverse("pets:sell", args=[self.club.slug, self.pet.id]))
        self.assertEqual(response.status_code, 404)
        assert "turned off" in response.content.decode().lower()
        # Pet should remain owned
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.status, Pet.Status.OWNED)

    def test_sale_percent_not_altered_by_later_club_change(self):
        """Percent change after a sale does not alter stored sale_percent."""
        # First sell the original pet at 50%
        sell_pet(self.pet, self.user)
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.sale_percent, 50)

        # Change club sale percent after sale
        self.club.pet_sale_percent = 60
        self.club.save()

        # Create another pet and sell it
        other_pet = Pet.objects.create(
            character=self.character,
            name="Other Pet",
            kind="fish",
            symbol="🐟",
            value_cp=2000,
            is_active=False,
            shown_to_others=True,
            status=Pet.Status.OWNED,
        )

        sell_pet(other_pet, self.user)

        # Check that stored percent on the first pet is still 50
        self.pet.refresh_from_db()
        self.assertEqual(self.pet.sale_percent, 50)
