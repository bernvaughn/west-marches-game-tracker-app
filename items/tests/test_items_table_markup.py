"""Tests for the Items table markup and CSS (I166)."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from items.models import Item

pytestmark = [pytest.mark.story("I166"), pytest.mark.django_db]


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


@pytest.fixture
def sample_items(club):
    """Create sample items for testing."""
    Item.objects.create(club=club, name="Sword", weight_hundredth_lb=300, value_cp=1500)
    Item.objects.create(club=club, name="Shield", weight_hundredth_lb=600, value_cp=2000)
    Item.objects.create(club=club, name="Ring", weight_hundredth_lb=5, value_cp=5000)


def test_weight_header_off_state(login, club_admin, club, sample_items):
    """Weight header in off state has no aria-sort, sort icon, and 'Sort by weight' label."""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    soup = BeautifulSoup(r.content, "html.parser")

    table = soup.select_one("table.wm-items-table")
    assert table is not None

    # Find the weight header (5th th in thead)
    headers = table.select("thead th")
    weight_th = headers[5]  # Name, Rarity, Magic type, Value, Weight
    assert "Weight" in weight_th.get_text()

    # Should have no aria-sort
    assert weight_th.get("aria-sort") is None

    # Link should have class wm-sort-link
    link = weight_th.find("a")
    assert link is not None
    assert "wm-sort-link" in link.get("class", [])

    # Link should have aria-label "Sort by weight"
    assert "Sort by weight" in link.get("aria-label", "")

    # Link should contain arrow-down-up icon
    svg = link.find("svg")
    assert svg is not None
    use = svg.find("use")
    assert use is not None
    assert "arrow-down-up" in use.get("href", "")

    # Should NOT contain ▲ or ▼ text
    assert "▲" not in weight_th.get_text()
    assert "▼" not in weight_th.get_text()


def test_weight_header_asc_state(login, club_admin, club, sample_items):
    """Weight header in asc state has aria-sort=ascending, sort-up icon, and correct label."""
    c = login(club_admin)
    r = c.get(url("index", club) + "?weight=asc")
    assert r.status_code == 200
    soup = BeautifulSoup(r.content, "html.parser")

    table = soup.select_one("table.wm-items-table")
    headers = table.select("thead th")
    weight_th = headers[5]

    # Should have aria-sort="ascending"
    assert weight_th.get("aria-sort") == "ascending"

    link = weight_th.find("a")
    assert link is not None
    assert "wm-sort-link" in link.get("class", [])

    # aria-label should indicate sorted ascending, sort descending
    aria_label = link.get("aria-label", "")
    assert "Weight, sorted ascending" in aria_label
    assert "Sort descending" in aria_label

    # Link should contain sort-up icon
    svg = link.find("svg")
    use = svg.find("use")
    assert "sort-up" in use.get("href", "")


def test_weight_header_desc_state(login, club_admin, club, sample_items):
    """Weight header in desc state has aria-sort=descending, sort-down icon, and correct label."""
    c = login(club_admin)
    r = c.get(url("index", club) + "?weight=desc")
    assert r.status_code == 200
    soup = BeautifulSoup(r.content, "html.parser")

    table = soup.select_one("table.wm-items-table")
    headers = table.select("thead th")
    weight_th = headers[5]

    # Should have aria-sort="descending"
    assert weight_th.get("aria-sort") == "descending"

    link = weight_th.find("a")
    assert link is not None

    # aria-label should indicate sorted descending, clear sort
    aria_label = link.get("aria-label", "")
    assert "Weight, sorted descending" in aria_label
    assert "Clear sort" in aria_label

    # Link should contain sort-down icon
    svg = link.find("svg")
    use = svg.find("use")
    assert "sort-down" in use.get("href", "")


def test_other_headers_are_plain_text(login, club_admin, club, sample_items):
    """Other headers (Name, Rarity, Magic type, Value, Characters,
    Held) are plain text, not links."""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    soup = BeautifulSoup(r.content, "html.parser")

    table = soup.select_one("table.wm-items-table")
    headers = table.select("thead th")

    # Check each header except Weight (index 5) and Actions (last)
    for i, th in enumerate(headers):
        if i == 5:  # Weight header - skip, tested separately
            continue
        if i == len(headers) - 1:  # Actions header - has visually-hidden span
            continue

        # Should not contain any <a> tag
        assert th.find("a") is None, f"Header {i} ({th.get_text().strip()}) should not be a link"

    # Actions header should have a visually-hidden span
    actions_th = headers[-1]
    visually_hidden = actions_th.find("span", class_="visually-hidden")
    assert visually_hidden is not None
    assert "Where to buy" in visually_hidden.get_text()


def test_filter_form_has_wm_items_filter_class(login, club_admin, club, sample_items):
    """Filter form has class wm-items-filter and no d-flex class."""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    soup = BeautifulSoup(r.content, "html.parser")

    form = soup.select_one("form.wm-items-filter")
    assert form is not None, "Form should have class wm-items-filter"

    # Should not have d-flex class
    form_classes = form.get("class", [])
    assert "d-flex" not in form_classes

    # Checkbox, Filter button, and Clear link should be direct children of the form
    # (The CSS grid depends on this structure)
    direct_children = list(form.children)
    # Filter out whitespace-only text nodes
    direct_elements = [c for c in direct_children if c.name is not None]

    # Should have: div (search), div (magic_type), div.form-check
    # (checkbox), button (Filter), a (Clear), hidden inputs
    # The hidden inputs are direct children but display: none
    child_tags = [c.name for c in direct_elements]
    assert "div" in child_tags
    assert "button" in child_tags
    assert "a" in child_tags

    # The form-check div should be a direct child
    details = form.find("details", recursive=False)
    assert details is not None, "Filters details should be direct child of form"
    assert details.select_one("div.form-check"), "Checkbox should sit inside the details"


def test_filter_form_structure_with_show_counts(login, club_admin, club, sample_items):
    """Filter form structure is correct when show_counts is True (admin view)."""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    soup = BeautifulSoup(r.content, "html.parser")

    form = soup.select_one("form.wm-items-filter")
    assert form is not None

    # Get direct child elements
    direct_elements = [c for c in form.children if c.name is not None]

    # Check all expected direct children exist
    # Search div, magic_type div, form-check div, Filter button, Clear link, hidden inputs
    search_div = None
    filter_btn = None
    clear_link = None

    for elem in direct_elements:
        if elem.name == "div":
            label = elem.find("label")
            if label and label.get("for") == "id_q":
                search_div = elem
        elif elem.name == "button" and elem.get("type") == "submit":
            filter_btn = elem
        elif elem.name == "a" and "btn" in elem.get("class", []):
            clear_link = elem

    assert search_div is not None, "Search div should be direct child of form"
    details = form.find("details", recursive=False)
    assert details is not None, "Filters details should be direct child of form"
    assert details.select_one("#id_magic_type"), "Magic type should sit inside the details"
    assert details.select_one("div.form-check"), "Form-check should sit inside the details"
    assert filter_btn is not None, "Filter button should be direct child of form"
    assert "Filter" in filter_btn.get_text()
    assert clear_link is not None, "Clear link should be direct child of form"
    assert "Clear" in clear_link.get_text()


def test_css_vertical_align_middle_for_items_table():
    """CSS guard: .wm-items-table cells have vertical-align: middle at all widths."""
    css_path = "static/css/areas/catalogue.css"
    with open(css_path) as f:
        css = f.read()

    # Should have a non-media-query rule for .wm-items-table :is(th, td) { vertical-align: middle; }
    assert ".wm-items-table :is(th, td) { vertical-align: middle; }" in css


def test_css_shop_stock_vertical_align_unchanged():
    """CSS guard: .wm-shop-stock td { vertical-align: middle; } rule still present."""
    css_path = "static/css/areas/catalogue.css"
    with open(css_path) as f:
        css = f.read()

    assert ".wm-shop-stock td { vertical-align: middle; }" in css


def test_weight_header_with_show_counts(login, club_admin, club, sample_items):
    """Weight header works correctly when show_counts=True (admin
    view with Characters/Held columns)."""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    soup = BeautifulSoup(r.content, "html.parser")

    table = soup.select_one("table.wm-items-table")
    headers = table.select("thead th")

    # With show_counts, columns are: Name, Rarity, Magic type,
    # Value, Weight, Characters, Held, Actions
    # Weight is at index 5 (after the select column)
    weight_th = headers[5]
    assert "Weight" in weight_th.get_text()

    link = weight_th.find("a")
    assert link is not None
    assert "wm-sort-link" in link.get("class", [])

    # Characters and Held headers should be plain text
    chars_th = headers[6]
    held_th = headers[7]
    assert chars_th.find("a") is None
    assert held_th.find("a") is None


def test_no_weight_equals_in_markup_desc_mode(login, club_admin, club, sample_items):
    """The literal text 'weight=' should not appear in markup in desc mode (regression test)."""
    c = login(club_admin)
    r = c.get(url("index", club) + "?weight=desc")
    assert r.status_code == 200
    content = r.content.decode()

    # The test_weight_sort_toggle_cycles_off_asc_desc asserts "weight=" not in content in desc mode
    # This ensures we don't accidentally include weight= in the off URL
    # The admin bulk tag form keeps the page URL in its hidden "next" input.
    soup = BeautifulSoup(content, "html.parser")
    for field in soup.select('input[name="next"]'):
        field.decompose()
    for link in soup.select('a[href*="sheet/export.csv"]'):
        link.decompose()  # The CSV link keeps the sort state on purpose.
    assert "weight=" not in str(soup)
