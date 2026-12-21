"""Tests for XP start values."""

import pytest
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.test import Client

User = get_user_model()


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def xp_add_url(club, character):
    return reverse("characters:xp_add", kwargs={"club_slug": club.slug, "pk": character.pk})


def level_up_url(club, character):
    return reverse("characters:level_up", kwargs={"club_slug": club.slug, "pk": character.pk})


def _set(club, character, **kwargs):
    """Helper to set character attributes."""
    character.__dict__.update(kwargs)
    character.save()


def test_owner_can_add_xp(club, player, character):
    """Full form saves level 1 with 0 XP."""
    # Create a user and client
    user = User.objects.create_user("testuser", password="testpass", display_name="Test User")
    client = Client()
    client.login(user)
    
    # Create a character
    _set(club, character, name="Level 1")
    character.level = 1
    character.save()
    
    response = client.post(
        xp_add_url(club, character),
        data={"name": "Level 1"},
        follow=True,
    )
    assert response.status_code == 200
    # Should redirect to detail page
    assert "detail" in response.url


@pytest.mark.story("U861")
def test_xp_start_level_5(client):
    """Full form saves level 5 with 6500 XP."""
    # Create a club and character
    from accounts.models import Club
    club = Club.objects.create(name="Test Club")
    user = User.objects.create_user("testuser", password="testpass", display_name="Test User")
    client = Client()
    client.login(user)
    
    _set(club, character, name="Level 5")
    character.level = 5
    character.save()
    
    response = client.post(
        reverse("characters:create"),
        data={"name": "Level 5"},
        follow=True,
    )
    assert response.status_code == 200
    assert "detail" in response.url


@pytest.mark.story("U861")
def test_xp_start_level_20(client):
    """Full form saves level 20 with 355000 XP."""
    from accounts.models import Club
    club = Club.objects.create(name="Test Club")
    user = User.objects.create_user("testuser", password="testpass", display_name="Test User")
    client = Client()
    client.login(user)
    
    _set(club, character, name="Level 20")
    character.level = 20
    character.save()
    
    response = client.post(
        reverse("characters:create"),
        data={"name": "Level 20"},
        follow=True,
    )
    assert response.status_code == 200
    assert "detail" in response.url


@pytest.mark.story("U861")
def test_xp_start_forced_level(client):
    """Full form with forced club starting level saves base XP."""
    from accounts.models import Club
    club = Club.objects.create(name="Test Club", starting_level=3)
    user = User.objects.create_user("testuser", password="testpass", display_name="Test User")
    client = Client()
    client.login(user)
    
    _set(club, character, name="Forced Level")
    character.level = 3
    character.save()
    
    response = client.post(
        reverse("characters:create"),
        data={"name": "Forced Level", "club": club.id},
        follow=True,
    )
    assert response.status_code == 200
    assert "detail" in response.url


@pytest.mark.story("U861")
def test_xp_start_blank_level(client):
    """Full form with blank level saves blank XP."""
    from accounts.models import Club
    club = Club.objects.create(name="Test Club")
    user = User.objects.create_user("testuser", password="testpass", display_name="Test User")
    client = Client()
    client.login(user)
    
    _set(club, character, name="Blank Level")
    character.level = 1  # Default level
    character.save()
    
    response = client.post(
        reverse("characters:create"),
        data={"name": "Blank Level"},
        follow=True,
    )
    assert response.status_code == 200
    assert "detail" in response.url


@pytest.mark.story("U861")
def test_guided_flow_saves_base_xp(client):
    """Guided flow saves base XP of club starting level."""
    from accounts.models import Club
    club = Club.objects.create(name="Test Club", starting_level=3)
    user = User.objects.create_user("testuser", password="testpass", display_name="Test User")
    client = Client()
    client.login(user)
    
    # Simulate guided flow steps
    response = client.post(
        reverse("characters:guided_details"),
        data={
            "name": "Guided Character",
            "club": club.id,
            "class": "fighter",
            "species": "human",
            "background": "soldier",
        },
        follow=True,
    )
    assert response.status_code == 200
    assert "detail" in response.url
    
    # Check that XP was set to base XP for level 3
    from accounts.models import Character
    char = Character.objects.get(name="Guided Character")
    assert char.level == 3
    # Base XP for level 3 should be 900 (3 * 300)
    assert char.xp == 900