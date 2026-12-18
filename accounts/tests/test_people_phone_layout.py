import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

pytestmark = [pytest.mark.story("U635"), pytest.mark.django_db]


def test_people_rows_stack_and_actions_have_words(club, club_admin, player, login):
    r = login(club_admin).get(reverse("accounts:index", args=[club.slug]))
    soup = BeautifulSoup(r.content.decode(), "html.parser")
    table = soup.select_one("table.wm-people-table")
    assert "wm-stack-table" in table["class"]
    assert not table.select(".wm-row-actions")
    for row in table.select("tbody tr"):
        for td in row.find_all("td")[1:]:
            if "actions" not in td.get("class", []):
                assert td.get("data-label")
    buttons = table.select(
        "td.actions .wm-people-actions a.btn, td.actions .wm-people-actions button"
    )
    assert buttons
    for b in buttons:
        visible = "".join(
            t for t in b.find_all(string=True) if not t.find_parent(class_="visually-hidden")
        )
        assert visible.strip()
