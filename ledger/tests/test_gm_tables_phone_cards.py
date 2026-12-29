from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from downtime.models import DowntimeAction
from ledger.models import LootParcel, LootParcelLine

pytestmark = [pytest.mark.story("U1001"), pytest.mark.django_db]

CSS = Path(settings.BASE_DIR) / "static" / "css" / "areas"


def _rows(response, selector):
    soup = BeautifulSoup(response.content.decode(), "html.parser")
    table = soup.select_one(selector)
    assert table is not None
    assert "wm-stack-table" in table["class"]
    return table.select("tbody tr")


def test_downtime_actions_stack_on_a_phone(club, club_admin, login):
    today = timezone.now().date()
    DowntimeAction.objects.create(club=club, name="Dated", start_date=today, end_date=today)
    DowntimeAction.objects.create(club=club, name="Open")
    response = login(club_admin).get(reverse("downtime:actions", args=[club.slug]))
    rows = {r.find("td").get_text(strip=True): r for r in _rows(response, "table.wm-data-table")}
    for row in rows.values():
        cells = row.find_all("td")
        assert [c.get("data-label") for c in cells[1:-1]] == [
            "Cost",
            "Start",
            "End",
            "Status",
            "Reward rows",
        ]
        assert not cells[0].get("data-label")
        assert cells[-1].select_one("a[href]")
    assert "wm-stack-blank" not in " ".join(rows["Dated"].find_all("td")[2]["class"])
    for td in rows["Open"].find_all("td")[2:4]:
        assert "wm-stack-blank" in td["class"]


def test_parcels_stack_on_a_phone(club, game_master, login, item):
    full = LootParcel.objects.create(club=club, name="Full", coins=50, created_by=game_master)
    LootParcelLine.objects.create(parcel=full, item=item, quantity=2)
    LootParcel.objects.create(club=club, name="Bare", created_by=game_master)
    response = login(game_master).get(reverse("ledger:parcels", args=[club.slug]))
    rows = {r.find("th").find("a").get_text(): r for r in _rows(response, "table.wm-parcel-table")}
    for row in rows.values():
        assert row.select_one('th[scope="row"] a.btn[href]')
        cells = row.find_all("td")
        assert [c.get("data-label") for c in cells] == [
            "Kind",
            "Found at",
            "Coins per character",
            "Items",
            "Total value",
            "One-time",
            "Updated",
        ]
    assert all(
        "wm-stack-blank" not in (c.get("class") or []) for c in rows["Full"].find_all("td")[2:4]
    )
    assert all("wm-stack-blank" in c["class"] for c in rows["Bare"].find_all("td")[2:4])


@pytest.mark.parametrize(
    ("name", "table_class"),
    [("downtime.css", "wm-downtime-actions-table"), ("catalogue.css", "wm-parcel-table")],
)
def test_phone_rule_holds_a_44px_target(name, table_class):
    css = (CSS / name).read_text()
    block = css.split("@media (max-width: 575.98px)")
    assert any(table_class in b and "--wm-size-touch" in b for b in block[1:])
