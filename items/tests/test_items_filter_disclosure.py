"""The item filters fold behind one Filters disclosure (U515)."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from items.models import Item
from items.tests.factories import ItemTagFactory

pytestmark = [pytest.mark.story("U515"), pytest.mark.django_db]


@pytest.fixture
def tag(club):
    t = ItemTagFactory.create(club, name="sword")
    Item.objects.create(club=club, name="Longsword", value_cp=1500).tags.add(t)
    return t


def _get(login, club_admin, club, query=""):
    c = login(club_admin)
    r = c.get(reverse("items:index", args=[club.slug]) + query)
    assert r.status_code == 200
    return r, BeautifulSoup(r.content.decode(), "html.parser")


@pytest.mark.parametrize("query", ["", "?q=x"])
def test_no_filters_reads_plain(login, club_admin, club, tag, query):
    r, soup = _get(login, club_admin, club, query)
    assert r.context["active_filter_count"] == 0
    assert soup.select_one("details.wm-items-filter-more > summary").get_text(strip=True) == (
        "Search and filter"
    )


def test_one_tag_counts_one(login, club_admin, club, tag):
    r, soup = _get(login, club_admin, club, f"?tag={tag.pk}")
    assert r.context["active_filter_count"] == 1
    assert soup.select_one("details > summary").get_text(strip=True) == "Search and filter (1)"


def test_tag_and_magic_type_count_two(login, club_admin, club, tag):
    r, soup = _get(login, club_admin, club, f"?tag={tag.pk}&magic_type=weapon")
    assert r.context["active_filter_count"] == 2
    assert soup.select_one("details > summary").get_text(strip=True) == "Search and filter (2)"


def test_no_weight_counts_and_has_value(login, club_admin, club, tag):
    r, soup = _get(login, club_admin, club, "?no_weight=1")
    assert r.context["active_filter_count"] == 1
    assert soup.select_one("#id_no_weight")["value"] == "1"


def test_details_is_closed_and_holds_filters(login, club_admin, club, tag):
    _, soup = _get(login, club_admin, club)
    details = soup.select_one("details.wm-items-filter-more")
    assert not details.has_attr("open")
    assert details.select_one("#id_magic_type")
    assert details.select_one("#id_no_weight")
    assert details.select_one(f"#id_tag_{tag.pk}")
    assert not details.select_one("#id_q")


@pytest.mark.story("U659")
def test_control_names_are_clear_and_unique(login, club_admin, club, tag):
    _, soup = _get(login, club_admin, club)
    names = [
        e.get_text(strip=True)
        for e in soup.select("form.wm-items-filter button, form.wm-items-filter a")
    ]
    assert "Apply" in names and "Reset" in names
    assert "Select none" in soup.get_text()
    assert "Filter" not in names and "Clear" not in soup.get_text()
    _, empty = _get(login, club_admin, club, "?q=zzzznothing")
    assert "Reset filters" in empty.get_text()
