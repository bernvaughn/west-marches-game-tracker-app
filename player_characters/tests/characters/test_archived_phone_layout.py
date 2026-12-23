"""The archived characters table reads as cards on a phone (U906)."""

from datetime import date
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

pytestmark = [pytest.mark.story("U906"), pytest.mark.django_db]

CSS = Path(settings.BASE_DIR) / "static" / "css" / "areas" / "characters.css"


def _table(login, user, club):
    r = login(user).get(reverse("characters:archived", args=[club.slug]))
    return BeautifulSoup(r.content.decode(), "html.parser").select_one("table.wm-data-table")


def _archive(character, **fields):
    character.archived_at = timezone.now()
    for k, v in fields.items():
        setattr(character, k, v)
    character.save()


def test_gm_table_is_stacked_with_labels(login, club, game_master, character):
    _archive(character)
    table = _table(login, game_master, club)
    assert "wm-stack-table" in table["class"]
    head = [th.get_text(strip=True) for th in table.select("thead th")]
    assert head == ["Name", "Class", "Level", "Archived", "Died", "Owner", "Action"]
    cells = table.select("tbody tr")[0].find_all("td")
    assert not cells[0].get("data-label")
    assert [c.get("data-label") for c in cells[1:]] == [
        "Class",
        None,
        "Archived",
        None,
        "Owner",
        None,
    ]
    assert cells[-1].select_one("form button").get_text(strip=True) == "Unarchive"


def test_died_cell_blank_only_when_alive(login, club, game_master, character):
    _archive(character)
    cells = _table(login, game_master, club).select("tbody tr td")
    assert "wm-stack-blank" in cells[4].get("class", [])
    _archive(character, died_on=date(2026, 12, 1))
    cells = _table(login, game_master, club).select("tbody tr td")
    assert "wm-stack-blank" not in cells[4].get("class", [])
    assert "Died" in cells[4].get_text()


def test_player_table_has_no_owner_label(login, club, player, character):
    _archive(character)
    table = _table(login, player, club)
    assert "wm-stack-table" in table["class"]
    assert not table.select('td[data-label="Owner"]')


def test_phone_rule_makes_unarchive_a_44px_target():
    css = CSS.read_text()
    block = css.split("@media (max-width: 575.98px) {", 1)[1]
    assert ".wm-archived-table td.actions .btn" in block
    assert "min-height: 44px" in block
