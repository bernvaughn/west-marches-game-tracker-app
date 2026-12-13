import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.test import Client

from accounts.models import Club, Membership, User
from agent_access.tokens import create_token
from character_options.models import Background, CharacterClass, Species
from items.models import Item
from items.tests.factories import make_container as _make_container
from items.tests.factories import make_diplomats_pack
from play_sessions.core import club_zone, to_club_local
from player_characters.models import Character

# Configure shared browser environment for all browser tests
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from browser_env import use_shared_browser  # noqa: E402

use_shared_browser()


@pytest.fixture(autouse=True)
def _fast_password_hasher(settings):
    """Hash passwords with MD5 in tests.

    Django's default PBKDF2 hasher is deliberately slow, and every user-creating
    fixture pays that cost. Tests only need passwords to round-trip, not to be secure.
    """
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def club(db):
    return Club.objects.create(name="Club A", slug="club-a")


@pytest.fixture
def other_club(db):
    return Club.objects.create(name="Club B", slug="club-b")


def _user(email, name, **extra):
    return User.objects.create_user(email, password="pw", display_name=name, **extra)


def _member(club, email, name, **flags):
    user = User.objects.create_user(email, password="pw", display_name=name)
    Membership.objects.create(user=user, club=club, **flags)
    return user


@pytest.fixture
def club_admin(club, db):
    return _member(club, "admin@example.com", "Admin", is_club_admin=True)


@pytest.fixture
def site_admin(db):
    return User.objects.create_superuser("siteadmin@example.com", password="pw", display_name="Site Admin")


@pytest.fixture
def game_master(club):
    return _member(club, "gm@example.com", "GM", is_game_master=True)


@pytest.fixture
def player(club):
    return _member(club, "player@example.com", "Player")


@pytest.fixture
def other_player(club):
    return _member(club, "other@example.com", "Other")


@pytest.fixture
def character(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name="Aria")


@pytest.fixture
def item(club):
    return Item.objects.create(club=club, name="Rope", value_cp=100)


@pytest.fixture
def login():
    def _login(user):
        client = Client()
        client.force_login(user)
        return client

    return _login


# Adventure contract fixtures
@pytest.fixture
def club_for_adventure(db):
    return Club.objects.create(name="Adventure Club", slug="adventure-club")


@pytest.fixture
def action_for_adventure(db, club_for_adventure):
    return DowntimeAction.objects.create(
        club=club_for_adventure,
        name="Adventure Action",
        description="Test action",
        cost=1,
    )


@pytest.fixture
def prompt_for_adventure(db, action_for_adventure):
    return AdventurePrompt.objects.create(
        action=action_for_adventure,
        text="Root Prompt",
        order=1,
        is_root=True,
    )


@pytest.fixture
def choice_for_adventure(db, prompt_for_adventure):
    return AdventureChoice.objects.create(
        prompt=prompt_for_adventure,
        label="Choice 1",
        order=1,
    )


@pytest.fixture
def outcome_for_adventure(db, action_for_adventure):
    return AdventureOutcome.objects.create(
        action=action_for_adventure,
        text="Outcome Text",
        weight=1,
        order=1,
    )


@pytest.fixture
def character_for_adventure(db, club_for_adventure):
    owner = Membership.objects.get(user=club_for_adventure.membership_set.first())
    return Character.objects.create(club=club_for_adventure, owner=owner, name="Adventure Character")


@pytest.fixture
def character_with_items(db, club_for_adventure):
    """Create a character with items for gate testing."""
    from player_characters.models import Character
    from items.models import Item
    
    character = Character.objects.create(
        name="Test Character",
        club=club_for_adventure,
        owner=club_for_adventure.membership_set.get(),
    )
    
    # Create test items
    item1 = Item.objects.create(name="Required Item", club=club_for_adventure)
    item2 = Item.objects.create(name="Tag Item", club=club_for_adventure)
    item3 = Item.objects.create(name="Another Item", club=club_for_adventure)
    
    # Assign items to character (simplified for test)
    # In real implementation, this would be handled by ledger.services
    return character, {item1.id: 2, item2.id: 1, item3.id: 0}  # holdings dict