import pytest
from django.urls import reverse

from accounts.models import Membership, User
from downtime import services
from ledger.services import Line, record

pytestmark = [pytest.mark.story("U955"), pytest.mark.django_db]

NAMELESS = "nameless-person@example.com"


@pytest.fixture
def nameless(club):
    user = User.objects.create_user(email=NAMELESS, display_name="")
    Membership.objects.create(user=user, club=club, is_game_master=True)
    return user


@pytest.fixture
def entries(club, character, nameless):
    record(character, "award", [Line(coins=100)], note="Reward", actor=nameless)
    services.award(character, 2, "points", by=nameless, club=club)


def history(club, character):
    return reverse("ledger:character_history", args=[club.slug, character.pk])


def test_str_uses_display_name_or_member(nameless):
    assert str(User(email="a@example.com", display_name="Ann")) == "Ann"
    assert str(nameless) == "Member"
    assert NAMELESS not in str(nameless)


def test_history_hides_email_from_player(login, player, club, character, entries):
    html = login(player).get(history(club, character)).content.decode()
    assert "Member" in html
    assert NAMELESS not in html


def test_history_shows_email_to_club_admin(login, club_admin, club, character, entries):
    html = login(club_admin).get(history(club, character)).content.decode()
    assert NAMELESS in html


def test_recent_changes_hides_email_from_gm(login, game_master, club, character, entries):
    sheet = reverse("characters:adjust", args=[club.slug, character.pk])
    html = login(game_master).get(sheet).content.decode()
    assert "Reward" in html
    assert NAMELESS not in html


def test_people_list_email_only_for_club_admin(login, player, club_admin, club, nameless):
    url = reverse("accounts:index", args=[club.slug])
    html = login(player).get(url).content.decode()
    assert "Member" in html
    assert NAMELESS not in html
    assert NAMELESS in login(club_admin).get(url).content.decode()
