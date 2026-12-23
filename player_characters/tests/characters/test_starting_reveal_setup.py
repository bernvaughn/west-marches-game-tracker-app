"""The starting gear reveal as part of guided setup."""

import pytest
from django.urls import reverse

from accounts.features import TOWN_FEATURES
from ledger.models import LedgerEntry
from ledger.services import Line, coin_balance, record
from ledger.templatetags.coins import coins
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


def test_in_setup_continue_opens_next_step(login, player, club, character, item, club_features_off):
    club_features_off(club, *TOWN_FEATURES)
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


@pytest.mark.story("U921")
def test_town_on_in_setup_offers_the_town(login, player, club, character, item):
    grant_starting_equipment(character, player, [(item, 1)])
    _open(character)
    step = setup.step_after(character, "gear")
    target = step.url if step else setup.hub_url(character)
    html = login(player).get(reveal_url(club, character)).content.decode()
    assert f'data-wm-town href="{reverse("shops:index", args=[club.slug])}"' in html
    assert "Go to the Town</a>" in html
    assert f"You have {coins(coin_balance(character))}." in html
    assert f'data-wm-skip href="{target}">Keep building</a>' in html
    assert "Skip</a>" not in html
    assert "Continue</a>" not in html
    assert 'data-auto-advance="false"' in html
    assert html.index("Go to the Town") < html.index("Keep building")
    character.refresh_from_db()
    assert character.setup_open


@pytest.mark.story("U921")
def test_town_balance_uses_the_whole_ledger(login, player, club, character, item):
    grant_starting_equipment(character, player, [(item, 1)])
    _open(character)
    before = coin_balance(character)
    record(
        character,
        LedgerEntry.Kind.AWARD,
        [Line(item=None, quantity=0, coins=250)],
        note="Bonus",
        actor=player,
    )
    html = login(player).get(reveal_url(club, character)).content.decode()
    assert coin_balance(character) == before + 250
    assert f"You have {coins(before + 250)}." in html


@pytest.mark.story("U921")
def test_town_off_in_setup_keeps_skip_and_continue(
    login, player, club, character, item, club_features_off
):
    club_features_off(club, *TOWN_FEATURES)
    grant_starting_equipment(character, player, [(item, 1)])
    _open(character)
    html = login(player).get(reveal_url(club, character)).content.decode()
    assert "Skip</a>" in html
    assert "Continue</a>" in html
    assert "data-wm-town" not in html
    assert "data-auto-advance" not in html


@pytest.mark.story("U921")
def test_town_closed_setup_keeps_sheet_link(login, player, club, character, item):
    grant_starting_equipment(character, player, [(item, 1)])
    html = login(player).get(reveal_url(club, character)).content.decode()
    assert "data-wm-town" not in html
    assert "Go to character sheet" in html
