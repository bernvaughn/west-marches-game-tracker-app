"""Starting XP through the full and guided character creation views."""

import pytest
from django.urls import reverse

from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U861")]


def _url(club, view, **kwargs):
    return reverse(f"characters:{view}", kwargs={"club_slug": club.slug, **kwargs})


@pytest.mark.parametrize(("level", "xp"), [(1, 0), (5, 6500), (20, 355000), (None, None)])
def test_full_create_sets_base_xp(club, player, login, level, xp):
    response = login(player).post(
        _url(club, "create"), {"name": "Aria", "level": "" if level is None else level}
    )
    assert response.status_code == 302
    character = Character.objects.get(club=club, name="Aria")
    assert (character.level, character.xp) == (level, xp)


def test_forced_level_sets_base_xp(club, player, login):
    club.starting_level = 5
    club.require_starting_level = True
    club.save(update_fields=["starting_level", "require_starting_level"])
    response = login(player).post(_url(club, "create"), {"name": "Aria", "level": 5, "xp": 123})
    assert response.status_code == 302
    character = Character.objects.get(club=club, name="Aria")
    assert (character.level, character.xp) == (5, 6500)


def test_create_hides_xp_input_and_edit_keeps_it(club, player, character, login):
    client = login(player)
    create = client.get(_url(club, "create"))
    edit = client.get(_url(club, "edit", pk=character.pk))
    assert create.status_code == edit.status_code == 200
    assert b'name="xp"' not in create.content
    assert b"data-level-xp" not in create.content
    assert b'name="xp"' in edit.content


def test_guided_create_shows_add_xp_on_owner_sheet(club, player, login):
    club.starting_level = 3
    club.save(update_fields=["starting_level"])
    client = login(player)
    response = client.post(_url(club, "guided_details"), {"name": "Aria"})
    assert response.status_code == 302
    character = Character.objects.get(club=club, name="Aria")
    sheet = client.get(_url(club, "detail", pk=character.pk))
    assert sheet.status_code == 200
    assert b"Add XP" in sheet.content
    assert f'action="{_url(club, "xp_add", pk=character.pk)}"'.encode() in sheet.content
    assert (character.level, character.xp) == (3, 900)
