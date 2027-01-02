from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.utils.formats import date_format

from ledger.services import Line, record
from ledger.tests.test_history_groups import hist, make_action, make_path_result, make_result

pytestmark = [pytest.mark.story("U1317"), pytest.mark.django_db]


def test_history_phone_summary(login, player, club, character, item):
    action = make_action(club)
    make_result(club, character, action, day=1)
    make_result(club, character, action, day=2)
    result = make_path_result(character, make_action(club, "Explore"))
    entry = record(character, "award", [Line(item=item, quantity=1)], note="Found treasure")

    response = login(player).get(hist(club, character))
    table = BeautifulSoup(response.content, "html.parser").select_one("table.wm-data-table")
    assert table.select_one("thead th:first-child.d-sm-none").text == "Entry"
    assert [th.text for th in table.select("th.wm-col-optional")] == [
        "Date",
        "Kind",
        "Note",
        "Lines",
        "By",
    ]
    rows = table.select("tbody tr")
    assert len(rows) == 3
    for row in rows:
        summary, *columns = row.find_all("td")
        assert "d-sm-none" in summary["class"]
        assert len(columns) == 5
        assert all("wm-col-optional" in cell["class"] for cell in columns)
        assert summary.select_one(".wm-date").text == columns[0].text

    plain, path, group = table.select("tbody td.d-sm-none")
    assert date_format(entry.date) in plain.text
    assert f"Award (#{entry.pk})" in plain.text
    assert "Found treasure" in plain.text
    line = plain.select_one(".wm-history-item")
    assert f"+1 {item.name}" in line.text
    assert line.select_one("a.wm-item-info")
    assert f"Downtime (#{result.pk})" in path.text
    assert "Door? – Open" in path.select_one(".wm-path").text
    assert "Odd Jobs Around Town x2" in group.select_one("details summary").text
    assert len(group.select(".wm-history-group-rows > li")) == 2
    assert "28 gp" in group.text


def test_history_item_keeps_info_beside_name():
    css = (Path(settings.BASE_DIR) / "static/css/areas/characters.css").read_text()
    rule = css.split(".wm-history-item {", 1)[1].split("}", 1)[0]
    assert "display: inline-flex" in rule
