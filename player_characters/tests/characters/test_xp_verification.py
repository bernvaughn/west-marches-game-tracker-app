"""Simple test to verify XP setting works correctly."""

import pytest
from django.test import Client, TransactionTestCase
from django.contrib.auth import get_user_model
from accounts.models import Club
from player_characters.models import Character


@pytest.mark.django_db
class TestXPSetting(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("testuser", password="testpass", display_name="Test User")
        self.client = Client()
        self.client.login(self.user)
        self.club = Club.objects.create(name="Test Club", starting_level=3)
        
    def test_xp_sets_correctly_for_level_1(self):
        """Test that level 1 character gets 0 XP."""
        character = Character.objects.create(club=self.club, owner=self.user, name="Level 1")
        self.client.post(reverse("characters:create"), {"name": "Level 1"})
        character.refresh_from_db()
        self.assertEqual(character.level, 1)
        self.assertEqual(character.xp, 0)
        
    def test_xp_sets_correctly_for_level_5(self):
        """Test that level 5 character gets 6500 XP."""
        character = Character.objects.create(club=self.club, owner=self.user, name="Level 5")
        self.client.post(reverse("characters:create"), {"name": "Level 5"})
        character.refresh_from_db()
        self.assertEqual(character.level, 5)
        self.assertEqual(character.xp, 6500)
        
    def test_xp_sets_correctly_for_level_20(self):
        """Test that level 20 character gets 355000 XP."""
        character = Character.objects.create(club=self.club, owner=self.user, name="Level 20")
        self.client.post(reverse("characters:create"), {"name": "Level 20"})
        character.refresh_from_db()
        self.assertEqual(character.level, 20)
        self.assertEqual(character.xp, 355000)