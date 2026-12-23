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


def _soup(client, url):
    return BeautifulSoup(client.get(url).content.decode(), "html.parser")


@pytest.fixture
def full_ledger(character, game_master, item):
    record(character, "award", [Line(item=item, quantity=1)], note="loot")
    CharacterStatusChange.objects.create(character=character, kind="died", note="Fell")
    DowntimePointEntry.objects.create(
        character=character, delta=3, note="Attended", kind="award", created_by=game_master
    )


@pytest.mark.story("U904")
def test_club_ledger_limits_rows_and_folds_lower_sections(club, game_master, login, full_ledger):
    soup = _soup(login(game_master), reverse("ledger:index", args=[club.slug]))
    bodies = soup.select("table.wm-data-table tbody")
    assert len(bodies) == 3
    assert all(b.get("data-wm-phone-limit") == "10" for b in bodies)
    for section in (
        soup.select_one("#points-section"),
        soup.find("h2", string="Deaths and archives").parent,
    ):
        assert section.has_attr("data-wm-phone-fold")
        assert section.find(recursive=False).name == "h2"
    assert len(soup.select_one("#points-section").find_all(recursive=False)) == 2


@pytest.mark.story("U904")
@pytest.mark.parametrize("query", ["status_page=1", "points_kind=award", "points_page=1"])
def test_folds_stay_open_after_a_reload_link(club, game_master, login, full_ledger, query):
    soup = _soup(login(game_master), reverse("ledger:index", args=[club.slug]) + "?" + query)
    status = soup.find("h2", string="Deaths and archives").parent
    points = soup.select_one("#points-section")
    if query.startswith("status"):
        assert not status.has_attr("data-wm-phone-fold")
    else:
        assert not points.has_attr("data-wm-phone-fold")


@pytest.mark.story("U904")
def test_history_page_is_not_shortened(club, character, game_master, login, full_ledger):
    r = login(game_master).get(reverse("ledger:character_history", args=[club.slug, character.pk]))
    html = r.content.decode()
    assert "data-wm-phone-limit" not in html
    assert "data-wm-phone-fold" not in html


@pytest.mark.story("U904")
def test_club_ledger_keeps_its_controls(club, game_master, login, full_ledger):
    html = login(game_master).get(reverse("ledger:index", args=[club.slug])).content.decode()
    assert 'id="points-kind"' in html
    assert reverse("ledger:index", args=[club.slug]) in html
