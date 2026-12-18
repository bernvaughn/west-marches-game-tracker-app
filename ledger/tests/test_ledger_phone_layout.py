from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import reverse

from downtime.models import DowntimePointEntry
from ledger.services import Line, record
from player_characters.models import CharacterStatusChange

pytestmark = [pytest.mark.story("U635"), pytest.mark.django_db]

CSS = Path(settings.BASE_DIR) / "static" / "css"


def _tables(html):
    return BeautifulSoup(html, "html.parser").select("table.wm-data-table")


def _check_stacked(table, head_cells):
    assert "wm-stack-table" in table["class"]
    for row in table.select("tbody tr"):
        cells = row.find_all("td")
        assert len(cells) >= head_cells
        for td in cells[head_cells:]:
            assert td.get("data-label")


def test_ledger_and_points_tables_stack_on_a_phone(club, character, game_master, login, item):
    record(character, "award", [Line(item=item, quantity=1), Line(coins=50)], note="loot")
    DowntimePointEntry.objects.create(
        character=character, delta=3, note="Attended", kind="award", created_by=game_master
    )
    r = login(game_master).get(reverse("ledger:index", args=[club.slug]))
    tables = _tables(r.content.decode())
    ledger = next(t for t in tables if "Changes" in t.thead.get_text())
    points = next(t for t in tables if "Points" in t.thead.get_text())
    _check_stacked(ledger, 2)
    _check_stacked(points, 2)
    CharacterStatusChange.objects.create(character=character, kind="died", note="Fell")
    r = login(game_master).get(reverse("ledger:index", args=[club.slug]))
    deaths = next(t for t in _tables(r.content.decode()) if "Event" in t.thead.get_text())
    _check_stacked(deaths, 2)


def test_ledger_filter_is_one_column_on_a_phone():
    css = (CSS / "areas" / "catalogue.css").read_text()
    assert "repeat(6" not in css.split(".wm-ledger-filter {", 1)[1].split("}", 1)[0]


def test_stack_rule_never_breaks_words():
    css = (CSS / "components.css").read_text()
    assert ".wm-stack-table td" in css
    assert "anywhere" not in css.split(".wm-stack-table td {", 1)[1].split("}", 1)[0]
