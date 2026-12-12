import pytest

from django.test import Client
from accounts.models import Membership, User
from items.models import Item
from ledger.services import Line, record
from player_characters.models import Character


def _character(club, user, name):
    owner = Membership.objects.get(user=user, club=club)
    return Character.objects.create(club=club, owner=owner, name=name)


def _session_id(user):
    # Log in before Playwright starts: its event loop blocks sync ORM calls.
    client = Client()
    client.force_login(user)
    return client.cookies["sessionid"].value


@pytest.fixture
def second_character(club, player):
    return _character(club, player, "Brannoc")


@pytest.fixture
def other_character(club, other_player):
    return _character(club, other_player, "Borin")


@pytest.fixture
def gm_character(club, game_master):
    return _character(club, game_master, "Gwen")


@pytest.fixture
def foreign_member(other_club):
    user = User.objects.create_user("foreign@example.com", password="pw", display_name="Foreign")
    Membership.objects.create(user=user, club=other_club)
    return user


@pytest.fixture
def foreign_character(other_club, foreign_member):
    return _character(other_club, foreign_member, "Fenn")


@pytest.fixture
def foreign_item(other_club):
    return Item.objects.create(club=other_club, name="Foreign Rope", value_cp=100)


@pytest.fixture
def second_item(club):
    return Item.objects.create(club=club, name="Torch", value_cp=1)


@pytest.fixture
def third_item(club):
    return Item.objects.create(club=club, name="Bow", value_cp=1)


@pytest.fixture
def fourth_item(club):
    return Item.objects.create(club=club, name="Cloak", value_cp=1)


@pytest.fixture
def funded(character, item):
    record(character, "award", [Line(coins=1000), Line(item=item, quantity=5)])
    return character