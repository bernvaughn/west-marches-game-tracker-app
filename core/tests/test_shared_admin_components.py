from urllib.parse import parse_qs

import pytest
from bs4 import BeautifulSoup
from django.template.loader import render_to_string

from core.sorting import sort_from_request

pytestmark = pytest.mark.story("U646")

FIELDS = {"name": "name", "level": "level", "coins": "coins"}


def _query(url):
    return {k: v[0] for k, v in parse_qs(url.lstrip("?")).items()}


def test_good_key_descending(rf):
    sort = sort_from_request(rf.get("/", {"sort": "level", "dir": "desc"}), FIELDS, "name")
    assert (sort.key, sort.direction) == ("level", "desc")
    assert sort.order_by[0].descending is True
    assert sort.order_by[0].nulls_last is True
    assert sort.columns["level"].aria == "descending"


def test_good_key_ascending(rf):
    sort = sort_from_request(rf.get("/", {"sort": "coins", "dir": "asc"}), FIELDS, "name")
    assert (sort.key, sort.direction) == ("coins", "asc")
    assert sort.order_by[0].descending is False
    assert sort.columns["coins"].aria == "ascending"


def test_bad_key_falls_back_to_default(rf):
    sort = sort_from_request(rf.get("/", {"sort": "nope", "dir": "asc"}), FIELDS, "-level")
    assert (sort.key, sort.direction) == ("level", "desc")


def test_bad_dir_is_asc(rf):
    sort = sort_from_request(rf.get("/", {"sort": "level", "dir": "sideways"}), FIELDS, "name")
    assert sort.direction == "asc"


def test_links_flip_active_and_start_inactive_at_asc(rf):
    sort = sort_from_request(rf.get("/", {"sort": "level", "dir": "asc"}), FIELDS, "name")
    assert _query(sort.columns["level"].url)["dir"] == "desc"
    assert _query(sort.columns["name"].url) == {"sort": "name", "dir": "asc"}
    assert sort.columns["name"].aria == "none"


def test_links_keep_q_and_filters_and_drop_page(rf):
    request = rf.get("/", {"q": "bram", "role": "gm", "page": "3"})
    sort = sort_from_request(request, FIELDS, "name")
    for column in sort.columns.values():
        query = _query(column.url)
        assert query["q"] == "bram"
        assert query["role"] == "gm"
        assert "page" not in query


def test_tab_nav_marks_active_tab():
    tabs = [
        {"label": "Add by email", "url": "/a", "active": True},
        {"label": "Waiting", "url": "/b", "active": False, "count": 2},
    ]
    html = render_to_string("components/tab_nav.html", {"tabs": tabs, "label": "Invites"})
    soup = BeautifulSoup(html, "html.parser")
    assert soup.nav["aria-label"] == "Invites"
    current = soup.select("a[aria-current=page]")
    assert [a.get_text(strip=True) for a in current] == ["Add by email"]
    assert "2" in soup.select("li")[1].get_text()


def test_save_bar_has_one_primary():
    html = (
        render_to_string("components/save_bar_open.html")
        + '<button class="btn btn-primary">Save</button><a href="#">Cancel</a>'
        + render_to_string("components/save_bar_close.html")
    )
    soup = BeautifulSoup(html, "html.parser")
    assert len(soup.select(".wm-save-bar .btn-primary")) == 1
