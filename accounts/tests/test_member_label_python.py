import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Membership
from ledger.services import Line, record
from player_characters.models import Character

pytestmark = [pytest.mark.story("U955"), pytest.mark.django_db]

NAMELESS = "nameless@example.com"


@pytest.fixture
def nameless(club):
    user = get_user_model().objects.create_user(NAMELESS, password="pw", display_name="")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def nameless_char(club, nameless):
    owner = Membership.objects.get(user=nameless, club=club)
    return Character.objects.create(club=club, owner=owner, name="Nobody")


def body(response):
    assert response.status_code == 200
    return response.content.decode()


def test_ledger_filters_hide_email_from_gm(login, club, game_master, nameless, nameless_char):
    record(nameless_char, "award", [Line(coins=5)], note="x", actor=nameless)
    html = body(login(game_master).get(reverse("ledger:index", args=[club.slug])))
    assert NAMELESS not in html
    assert "Member" in html


def test_ledger_filters_show_email_to_admin(login, club, club_admin, nameless):
    html = body(login(club_admin).get(reverse("ledger:index", args=[club.slug])))
    assert NAMELESS in html


def test_pet_form_hides_email_from_gm(login, club, game_master, nameless, nameless_char):
    html = body(login(game_master).get(reverse("pets:create", args=[club.slug])))
    assert NAMELESS not in html
    assert "Nobody — Member" in html


def test_pet_form_shows_email_to_admin(login, club, club_admin, nameless, nameless_char):
    html = body(login(club_admin).get(reverse("pets:create", args=[club.slug])))
    assert f"Nobody — {NAMELESS}" in html


def slips(client, club, character):
    url = reverse("characters:slips_print", args=[club.slug])
    return body(client.get(url, {"characters": character.pk}))


def test_slips_hide_email_from_gm(login, club, game_master, nameless, nameless_char):
    html = slips(login(game_master), club, nameless_char)
    assert NAMELESS not in html
    assert "Member" in html


def test_slips_show_own_email_to_owner(login, club, nameless, nameless_char):
    assert NAMELESS in slips(login(nameless), club, nameless_char)


def test_slips_show_email_to_admin(login, club, club_admin, nameless, nameless_char):
    assert NAMELESS in slips(login(club_admin), club, nameless_char)
