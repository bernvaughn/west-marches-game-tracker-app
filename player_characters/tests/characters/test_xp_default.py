"""New-character form: blank XP defaults to the base XP of the level, with a note."""

import pytest
from django.urls import reverse

from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U668")]


def _create(club):
    return reverse("characters:create", kwargs={"club_slug": club.slug})


def _post(client, club, **data):
    return client.post(_create(club), {"name": "Aria", **data})


@pytest.mark.parametrize("level,xp", [(1, 0), (5, 6500), (20, 355000)])
def test_blank_xp_gets_level_base(club, player, login, level, xp):
    assert _post(login(player), club, level=str(level), xp="").status_code == 302
    assert Character.objects.get(name="Aria").xp == xp


@pytest.mark.parametrize("typed", ["100", "0"])
def test_typed_xp_is_kept(club, player, login, typed):
    _post(login(player), club, level="5", xp=typed)
    assert Character.objects.get(name="Aria").xp == int(typed)


@pytest.mark.parametrize("level", ["", "21"])
def test_bad_level_leaves_xp_blank(club, player, login, level):
    _post(login(player), club, level=level, xp="")
    character = Character.objects.filter(name="Aria").first()
    assert character is None or character.xp is None


def test_create_page_shows_note_for_initial_level(club, player, login):
    html = login(player).get(_create(club)).content.decode()
    assert "Level 1 starts at 0 XP." in html
    assert "data-level-xp" in html


@pytest.mark.parametrize(
    "level,note", [(1, "Level 1 starts at 0 XP."), (20, "Level 20 starts at 355,000 XP.")]
)
def test_rerender_shows_note_for_posted_level(club, player, login, level, note):
    response = _post(login(player), club, name="", level=str(level), xp="")
    assert response.status_code == 200
    assert note in response.content.decode()


def test_edit_page_has_no_note_and_never_fills_xp(club, player, character, login):
    url = reverse("characters:edit", kwargs={"club_slug": club.slug, "pk": character.pk})
    html = login(player).get(url).content.decode()
    assert "data-level-xp" not in html
    assert " starts at " not in html


def test_forced_level_drives_default_and_note(club, player, login):
    club.starting_level = 5
    club.require_starting_level = True
    club.save()
    client = login(player)
    assert "Level 5 starts at 6,500 XP." in client.get(_create(club)).content.decode()
    _post(client, club, level="5", xp="")
    assert Character.objects.get(name="Aria").xp == 6500


def test_suggested_level_note(club, player, login):
    club.starting_level = 3
    club.save()
    assert "Level 3 starts at 900 XP." in login(player).get(_create(club)).content.decode()
