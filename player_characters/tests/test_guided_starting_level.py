import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db

REASON = "This club starts new characters at level"


def _get(club, login, player):
    return login(player).get(reverse("characters:guided", args=[club.slug])).content.decode()


@pytest.mark.story("U1114")
def test_level_one_club_says_level_one_plainly(club, login, player):
    html = _get(club, login, player)
    assert "Your character starts at level 1." in html
    assert REASON not in html


@pytest.mark.story("U1114")
@pytest.mark.story("U1115")
def test_higher_level_club_says_level_and_reason(club, login, player):
    club.starting_level = 3
    club.save()
    html = _get(club, login, player)
    assert "Your character starts at level 3." in html
    assert f"{REASON} 3." in html


@pytest.mark.story("U1115")
def test_required_level_one_shows_reason(club, login, player):
    club.require_starting_level = True
    club.save()
    assert f"{REASON} 1." in _get(club, login, player)
