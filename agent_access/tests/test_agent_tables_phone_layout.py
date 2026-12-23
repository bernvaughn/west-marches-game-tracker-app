from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from agent_access.models import AgentConnection, ProposedChange

pytestmark = [pytest.mark.story("U906"), pytest.mark.django_db]

CSS = Path(settings.BASE_DIR) / "static" / "css" / "areas" / "agent.css"


def _table(response):
    return BeautifulSoup(response.content.decode(), "html.parser").select_one("table")


def _labels(row):
    return [td.get("data-label") for td in row.find_all("td")]


@pytest.fixture
def change(club, gm_connection):
    return ProposedChange.objects.create(
        club=club,
        connection=gm_connection[0] if isinstance(gm_connection, tuple) else gm_connection,
        kind="shop_create",
        payload={"name": "Shop A"},
        status="pending",
    )


def test_pending_changes_table_is_cards(club_admin_client, club, change):
    r = club_admin_client.get(reverse("agent_access:changes", args=[club.slug]))
    table = _table(r)
    assert {"wm-stack-table", "wm-agent-table--pick"} <= set(table["class"])
    heads = [th.get_text(strip=True) for th in table.select("thead th")]
    assert heads == ["", "Kind", "Summary", "Status", "Proposed by", "Created", ""]
    row = table.select_one("tbody tr")
    assert _labels(row) == [None, "Kind", None, "Status", "Proposed by", "Created", None]
    cells = row.find_all("td")
    assert cells[0].select_one('label.wm-agent-pick-label > input[name="change_ids"]')
    assert cells[-1].find("a").get_text(strip=True) == "Review"


def test_other_tab_table_is_cards(club_admin_client, club, change):
    ProposedChange.objects.filter(pk=change.pk).update(status="approved")
    r = club_admin_client.get(
        reverse("agent_access:changes", args=[club.slug]) + "?status=approved"
    )
    table = _table(r)
    assert "wm-stack-table" in table["class"]
    assert "wm-agent-table--pick" not in table["class"]
    row = table.select_one("tbody tr")
    assert _labels(row) == ["Kind", None, "Status", "Proposed by", "Created", None]


def test_connections_table_is_cards(gm_client, club, gm_connection):
    r = gm_client.get(reverse("agent_access:connections", args=[club.slug]))
    table = _table(r)
    assert "wm-stack-table" in table["class"]
    row = table.select_one("tbody tr")
    assert _labels(row) == [
        None, "Kind", "Prefix", "Created", "Expires", "Last used", "Status", None,
    ]  # fmt: skip
    assert row.find("button").get_text(strip=True) == "Revoke"
    AgentConnection.objects.update(revoked_at=timezone.now())
    r = gm_client.get(reverse("agent_access:connections", args=[club.slug]))
    last = _table(r).select_one("tbody tr").find_all("td")[-1]
    assert "wm-stack-blank" in last["class"]


def test_phone_css_gives_a_44px_tap_area():
    block = CSS.read_text().rsplit("@media (max-width: 575.98px)", 1)[1]
    assert ".wm-agent-pick-label" in block
    assert "min-height: var(--wm-size-touch)" in block
