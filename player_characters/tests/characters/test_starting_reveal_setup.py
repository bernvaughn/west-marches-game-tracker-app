"""The starting gear reveal as part of guided setup."""

import pytest

from player_characters import setup
from player_characters.tests.characters.test_starting_reveal import (
    detail_url,
    grant_starting_equipment,
    reveal_url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.story("U805")]


def _open(character):
    character.setup_open = True
    character.save(update_fields=["setup_open"])


def test_in_setup_continue_opens_next_step(login, player, club, character, item):
    grant_starting_equipment(character, player, [(item, 1)])
    _open(character)
    step = setup.step_after(character, "gear")
    target = step.url if step else setup.hub_url(character)
    html = login(player).get(reveal_url(club, character)).content.decode()
    assert "Continue</a>" in html
    assert f'data-sheet-url="{target}"' in html
    assert f'data-wm-skip href="{target}"' in html
    assert "Go to character sheet" not in html


def test_outside_setup_goes_to_sheet(login, player, club, character, item):
    grant_starting_equipment(character, player, [(item, 1)])
    html = login(player).get(reveal_url(club, character)).content.decode()
    assert "Go to character sheet" in html
    assert f'data-sheet-url="{detail_url(club, character)}"' in html


def test_in_setup_without_entry_moves_on(login, player, club, character):
    _open(character)
    response = login(player).get(reveal_url(club, character))
    assert response.status_code == 302
