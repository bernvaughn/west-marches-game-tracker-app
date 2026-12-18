"""Character lists on a phone: one stacked name cell, no repeated "Level" (U143, U147)."""

import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone

from player_characters.models import Character

pytestmark = pytest.mark.django_db

PAGES = [
    pytest.param("characters:directory", "Player: ", marks=pytest.mark.story("U143")),
    pytest.param("characters:index", "Owner: ", marks=pytest.mark.story("U143")),
    pytest.param("characters:fallen", "Owner: ", marks=pytest.mark.story("U147")),
]


@pytest.fixture
def fallen(character):
    Character.objects.filter(pk=character.pk).update(
        level=3,
        species="Human",
        died_on=timezone.localdate(),
        death_note="Fell in the Goblin Caves.",
    )
    return character


def _soup(login, user, club, page):
    resp = login(user).get(reverse(page, args=[club.slug]))
    assert resp.status_code == 200
    return BeautifulSoup(resp.content.decode(), "html.parser")


@pytest.mark.parametrize(("page", "owner_label"), PAGES)
def test_badge_and_note_are_not_inside_the_chip(
    login, game_master, club, fallen, page, owner_label
):
    soup = _soup(login, game_master, club, page)
    assert soup.select(".wm-badge")
    assert not soup.select(".wm-chip .wm-badge, .wm-chip .wm-life-note")


@pytest.mark.parametrize(("page", "owner_label"), PAGES)
def test_level_cell_has_only_the_number(login, game_master, club, fallen, page, owner_label):
    soup = _soup(login, game_master, club, page)
    cells = [td.get_text(strip=True) for td in soup.select("tbody tr td.d-sm-table-cell")]
    assert "3" in cells
    assert "Level 3" not in cells


@pytest.mark.parametrize(("page", "owner_label"), PAGES)
def test_name_cell_stacks_summary_and_owner(login, game_master, club, fallen, page, owner_label):
    soup = _soup(login, game_master, club, page)
    cell = soup.select_one("tbody tr td")
    summary = cell.select_one(".wm-char-summary").get_text(strip=True)
    assert "Level 3" in summary
    owner = cell.select_one(".wm-char-owner").get_text(strip=True)
    assert owner.startswith(owner_label.strip())
    assert fallen.owner.user.display_name in owner
    assert "Died" in cell.get_text()
    assert "Fell in the Goblin Caves." in cell.get_text()


@pytest.mark.parametrize(("page", "owner_label"), PAGES)
def test_other_cells_hide_on_a_phone(login, game_master, club, fallen, page, owner_label):
    soup = _soup(login, game_master, club, page)
    for td in soup.select("tbody tr")[0].find_all("td")[1:]:
        assert {"d-none", "d-sm-table-cell"} <= set(td["class"])


@pytest.mark.story("U143")
def test_life_note_breaks_only_between_words():
    css = Path("static/css/areas/characters.css").read_text()
    rule = re.search(r"\.wm-life-note\s*\{[^}]*\}", css).group(0)
    assert "overflow-wrap: anywhere" not in rule
