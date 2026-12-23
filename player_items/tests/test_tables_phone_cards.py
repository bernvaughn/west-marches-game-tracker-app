from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import reverse

from agent_access.models import ProposedItem
from player_items.models import PlayerItem

pytestmark = [pytest.mark.story("U1001"), pytest.mark.django_db]

CSS = Path(settings.BASE_DIR) / "static" / "css" / "areas"


def _table(response):
    return BeautifulSoup(response.content.decode(), "html.parser").select_one("table")


def test_proposed_items_table_is_cards(club_admin_client, club):
    ProposedItem.objects.create(club=club, name="Gem", value_cp=0)
    r = club_admin_client.get(reverse("agent_access:proposed_items", args=[club.slug]))
    table = _table(r)
    assert "wm-stack-table" in table["class"]
    row = table.select_one("tbody tr")
    cells = row.find_all("td")
    assert [td.get("data-label") for td in cells] == [
        None,
        "Value",
        "Status",
        "Proposed by",
        "Created",
        None,
    ]
    assert "wm-stack-blank" in cells[1]["class"]
    assert "wm-stack-blank" in cells[3]["class"]
    assert cells[-1].find("a").get_text(strip=True) == "Review"


def test_review_table_is_cards(club_admin_client, club, character):
    PlayerItem.objects.create(club=club, character=character, name="Sword", quantity=2)
    r = club_admin_client.get(reverse("player_items:review", args=[club.slug]))
    table = _table(r)
    assert {"wm-stack-table", "wm-player-review-table"} <= set(table["class"])
    row = table.select_one("tbody tr")
    cells = row.find_all("td")
    assert [td.get("data-label") for td in cells] == [
        None,
        None,
        "Total qty",
        "Holders",
        "First added",
        "Last added",
        None,
    ]
    assert [a.get_text(strip=True) for a in cells[-1].find_all("a")] == ["Leave as is", "Promote"]
    assert len(table.select("thead a.wm-sort-link")) == 5
    assert table.select_one("thead #select-all")


def test_review_head_bar_css_stays_visible():
    css = (CSS / "accounts.css").read_text()
    assert ".wm-player-review-table.wm-stack-table thead { display: block; }" in css
