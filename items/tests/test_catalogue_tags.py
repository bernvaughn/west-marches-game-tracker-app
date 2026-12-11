"""Tests for catalogue tag badges and tag filter (U205)."""

from urllib.parse import parse_qsl, urlsplit

import pytest
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from items.tests.factories import ItemTagFactory

pytestmark = [pytest.mark.story("U205"), pytest.mark.django_db]


def url(name, club, *args):
    return reverse(f"items:{name}", args=[club.slug, *args])


@pytest.fixture
def tags(club):
    """Create tags for the club."""
    sword = ItemTagFactory.create(club, name="Sword")
    metal = ItemTagFactory.create(club, name="Metal")
    shield = ItemTagFactory.create(club, name="Shield")
    retired = ItemTagFactory.create(club, name="Retired Tag", retired=True)
    return {"sword": sword, "metal": metal, "shield": shield, "retired": retired}


@pytest.fixture
def items_with_tags(club, tags):
    """Create items with various tag combinations."""
    sword_item = Item.objects.create(club=club, name="Longsword", value_cp=1500)
    sword_item.tags.add(tags["sword"], tags["metal"])

    shield_item = Item.objects.create(club=club, name="Shield", value_cp=1000)
    shield_item.tags.add(tags["shield"], tags["metal"])

    dagger_item = Item.objects.create(club=club, name="Dagger", value_cp=200)
    dagger_item.tags.add(tags["sword"])

    plain_item = Item.objects.create(club=club, name="Rope", value_cp=50)

    return {
        "sword": sword_item,
        "shield": shield_item,
        "dagger": dagger_item,
        "plain": plain_item,
    }


@pytest.fixture
def other_club_tags(other_club):
    """Create tags in another club."""
    return ItemTagFactory.create(other_club, name="Foreign Tag")


@pytest.fixture
def membership(club, club_admin):
    return Membership.objects.get(user=club_admin, club=club)


def _find_link(soup, text):
    """Find an anchor whose visible text contains ``text``."""
    for a in soup.find_all("a"):
        if text in a.get_text():
            return a
    return None


def _params(href):
    """Parse query string from an href into a list of (key, value) pairs."""
    return parse_qsl(urlsplit(href).query)


def test_badges_show_for_each_item(login, club_admin, club, items_with_tags):
    """Tags appear as badges in the Name cell, in alphabetical order."""
    c = login(club_admin)
    r = c.get(url("index", club))
    assert r.status_code == 200
    content = r.content.decode()

    # Check tags appear for items that have them
    assert "Metal" in content
    assert "Shield" in content
    assert "Sword" in content

    # Check alphabetical order: Metal, Shield, Sword (for Shield item)
    # Metal, Sword (for Longsword item)
    # Sword (for Dagger item)
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    table = soup.select_one("table.wm-items-table")
    rows = table.select("tbody tr")

    # Find Longsword row - should have Metal, Sword badges
    longsword_row = None
    shield_row = None
    dagger_row = None
    for row in rows:
        name_cell = row.select_one("td a")
        if name_cell and name_cell.get_text(strip=True) == "Longsword":
            longsword_row = row
        elif name_cell and name_cell.get_text(strip=True) == "Shield":
            shield_row = row
        elif name_cell and name_cell.get_text(strip=True) == "Dagger":
            dagger_row = row

    assert longsword_row is not None
    assert shield_row is not None
    assert dagger_row is not None

    # Check badge order in Longsword row (Metal, Sword)
    longsword_badges = [b.get_text(strip=True) for b in longsword_row.select(".wm-badge")]
    assert longsword_badges == ["Metal", "Sword"]

    # Check badge order in Shield row (Metal, Shield)
    shield_badges = [b.get_text(strip=True) for b in shield_row.select(".wm-badge")]
    assert shield_badges == ["Metal", "Shield"]

    # Check badge order in Dagger row (Sword)
    dagger_badges = [b.get_text(strip=True) for b in dagger_row.select(".wm-badge")]
    assert dagger_badges == ["Sword"]


def test_no_n1_query_for_tags(login, club_admin, club, items_with_tags):
    """Prefetch avoids N+1: query count same for 3 items vs 10 items."""
    from django.db import connection

    c = login(club_admin)

    # First, measure with 3 items (already created by fixture)
    with CaptureQueriesContext(connection) as ctx3:
        r = c.get(url("index", club))
        assert r.status_code == 200
    count_3 = len(ctx3.captured_queries)

    # Add 7 more items with tags
    for i in range(7):
        item = Item.objects.create(club=club, name=f"Item {i}", value_cp=100)
        item.tags.add(items_with_tags["sword"].tags.first())

    with CaptureQueriesContext(connection) as ctx10:
        r = c.get(url("index", club))
        assert r.status_code == 200
    count_10 = len(ctx10.captured_queries)

    # Query count should be the same (or very close, within 1-2 for auth)
    assert count_10 <= count_3 + 2


def test_filter_by_one_tag(login, club_admin, club, items_with_tags, tags):
    """Filter by one tag shows only items with that tag."""
    c = login(club_admin)

    # Filter by Sword tag
    r = c.get(url("index", club) + f"?tag={tags['sword'].pk}")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    assert "Longsword" in names
    assert "Dagger" in names
    assert "Shield" not in names
    assert "Rope" not in names


def test_filter_by_two_tags(login, club_admin, club, items_with_tags, tags):
    """Filter by two tags shows only items with both tags (AND logic)."""
    c = login(club_admin)

    # Filter by Sword AND Metal - only Longsword has both
    r = c.get(url("index", club) + f"?tag={tags['sword'].pk}&tag={tags['metal'].pk}")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    assert "Longsword" in names
    assert "Dagger" not in names  # has Sword but not Metal
    assert "Shield" not in names  # has Metal but not Sword
    assert "Rope" not in names


def test_foreign_club_tag_ignored(login, club_admin, club, items_with_tags, other_club_tags):
    """Tag from another club is ignored (all items show)."""
    c = login(club_admin)

    # Use foreign club's tag ID
    r = c.get(url("index", club) + f"?tag={other_club_tags.pk}")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    # All items should show since foreign tag is ignored
    assert "Longsword" in names
    assert "Shield" in names
    assert "Dagger" in names
    assert "Rope" in names


def test_unknown_tag_id_ignored(login, club_admin, club, items_with_tags):
    """Unknown/non-existent tag ID is ignored."""
    c = login(club_admin)

    r = c.get(url("index", club) + "?tag=99999")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    assert "Longsword" in names
    assert "Shield" in names
    assert "Dagger" in names
    assert "Rope" in names


def test_non_numeric_tag_ignored(login, club_admin, club, items_with_tags):
    """Non-numeric tag parameter is ignored."""
    c = login(club_admin)

    r = c.get(url("index", club) + "?tag=abc")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    assert "Longsword" in names
    assert "Shield" in names
    assert "Dagger" in names
    assert "Rope" in names


def test_retired_unused_tag_ignored(login, club_admin, club, items_with_tags, tags):
    """Retired tag not in use is ignored."""
    c = login(club_admin)

    r = c.get(url("index", club) + f"?tag={tags['retired'].pk}")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    # All items show since retired unused tag is ignored
    assert "Longsword" in names
    assert "Shield" in names
    assert "Dagger" in names
    assert "Rope" in names


def test_retired_in_use_tag_accepted(login, club_admin, club, items_with_tags, tags):
    """Retired tag that is in use is accepted."""
    c = login(club_admin)

    # Add retired tag to an item
    items_with_tags["sword"].tags.add(tags["retired"])

    r = c.get(url("index", club) + f"?tag={tags['retired'].pk}")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    # Only the item with the retired tag should show
    assert "Longsword" in names
    assert "Shield" not in names
    assert "Dagger" not in names
    assert "Rope" not in names


def test_filter_works_with_search(login, club_admin, club, items_with_tags, tags):
    """Tag filter works together with search query."""
    c = login(club_admin)

    # Search for "Long" with Sword tag - only Longsword matches both
    r = c.get(url("index", club) + f"?q=Long&tag={tags['sword'].pk}")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    assert "Longsword" in names
    assert "Dagger" not in names  # has Sword but doesn't match "Long"


def test_filter_preserves_magic_type_no_weight(login, club_admin, club, items_with_tags, tags):
    """Tag filter works with magic_type and no_weight filters."""
    c = login(club_admin)

    # Add magic_type to items
    items_with_tags["sword"].magic_type = "weapon"
    items_with_tags["sword"].save()
    items_with_tags["dagger"].magic_type = "weapon"
    items_with_tags["dagger"].save()

    # Filter by Sword tag and magic_type=weapon
    r = c.get(url("index", club) + f"?tag={tags['sword'].pk}&magic_type=weapon")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    assert "Longsword" in names
    assert "Dagger" in names
    assert "Shield" not in names


def test_show_retired_link_keeps_tags(login, club_admin, club, items_with_tags, tags):
    """Show retired link has retired=1 once, plus filter params each once."""
    c = login(club_admin)

    # Create a retired item with tag
    retired_item = Item.objects.create(club=club, name="Retired Sword", value_cp=100, retired=True)
    retired_item.tags.add(tags["sword"])

    r = c.get(url("index", club) + f"?tag={tags['sword'].pk}&magic_type=weapon&no_weight=1&q=test")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    show_link = _find_link(soup, "Show retired")
    assert show_link is not None

    params = _params(show_link.get("href", ""))
    param_dict = {}
    for k, v in params:
        param_dict.setdefault(k, []).append(v)

    # retired=1 exactly once
    assert param_dict.get("retired") == ["1"]

    # tag appears once
    assert param_dict.get("tag") == [str(tags["sword"].pk)]

    # magic_type, no_weight, q each once
    assert param_dict.get("magic_type") == ["weapon"]
    assert param_dict.get("no_weight") == ["1"]
    assert param_dict.get("q") == ["test"]


def test_hide_retired_link_keeps_tags(login, club_admin, club, items_with_tags, tags):
    """Hide retired link has no retired, filter params each once."""
    c = login(club_admin)

    # Create a retired item with tag
    retired_item = Item.objects.create(club=club, name="Retired Sword", value_cp=100, retired=True)
    retired_item.tags.add(tags["sword"])

    r = c.get(
        url("index", club)
        + f"?tag={tags['sword'].pk}&magic_type=weapon&no_weight=1&q=test&retired=1"
    )
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    hide_link = _find_link(soup, "Hide retired")
    assert hide_link is not None

    params = _params(hide_link.get("href", ""))
    param_dict = {}
    for k, v in params:
        param_dict.setdefault(k, []).append(v)

    # No retired param
    assert "retired" not in param_dict

    # tag appears once
    assert param_dict.get("tag") == [str(tags["sword"].pk)]

    # magic_type, no_weight, q each once
    assert param_dict.get("magic_type") == ["weapon"]
    assert param_dict.get("no_weight") == ["1"]
    assert param_dict.get("q") == ["test"]


def test_clear_link_drops_tags_keeps_retired(login, club_admin, club, items_with_tags, tags):
    """Clear link drops tag parameters but keeps retired=1."""
    c = login(club_admin)

    r = c.get(url("index", club) + f"?q=test&tag={tags['sword'].pk}&retired=1")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    clear_link = _find_link(soup, "Clear")
    assert clear_link is not None
    clear_href = clear_link.get("href", "")
    assert "tag=" not in clear_href
    assert "q=" not in clear_href
    assert "retired=1" in clear_href


def test_weight_sort_link_keeps_two_tags(login, club_admin, club, items_with_tags, tags):
    """Weight sort link preserves two tag parameters."""
    c = login(club_admin)

    # Request with two tags and weight sort asc
    r = c.get(url("index", club) + f"?tag={tags['sword'].pk}&tag={tags['metal'].pk}&weight=asc")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")

    # Find the weight sort link header cell
    table = soup.select_one("table.wm-items-table")
    headers = table.select("thead th")
    weight_th = headers[4]
    link = weight_th.find("a")
    assert link is not None

    href = link.get("href", "")
    params = _params(href)
    param_dict = {}
    for k, v in params:
        param_dict.setdefault(k, []).append(v)

    # Both tag params appear once each
    assert sorted(param_dict.get("tag", [])) == sorted(
        [str(tags["sword"].pk), str(tags["metal"].pk)]
    )
    assert len(param_dict.get("tag", [])) == 2

    # weight=desc toggles the sort
    assert param_dict.get("weight") == ["desc"]

    # no_weight does not appear
    assert "no_weight" not in param_dict


def test_tag_options_in_context(login, club_admin, club, items_with_tags, tags):
    """Template context includes tag_options and selected_tag_ids."""
    c = login(club_admin)

    r = c.get(url("index", club) + f"?tag={tags['sword'].pk}&tag={tags['metal'].pk}")
    assert r.status_code == 200

    # Check context has tag_options and selected_tag_ids
    assert "tag_options" in r.context
    assert "selected_tag_ids" in r.context

    tag_options = r.context["tag_options"]
    selected = r.context["selected_tag_ids"]

    # Should include active tags
    tag_names = [t.name for t in tag_options]
    assert "Sword" in tag_names
    assert "Metal" in tag_names
    assert "Shield" in tag_names
    # Should include selected retired tag (if any selected)
    # But retired unused tag should not be in options
    assert "Retired Tag" not in tag_names

    # Selected should match
    assert set(selected) == {tags["sword"].pk, tags["metal"].pk}


def test_cross_club_tag_not_in_filter_options(login, club_admin, club, other_club_tags):
    """Another club's tag never appears in filter options."""
    c = login(club_admin)

    r = c.get(url("index", club))
    assert r.status_code == 200

    tag_options = r.context["tag_options"]
    tag_names = [t.name for t in tag_options]

    assert "Foreign Tag" not in tag_names


def test_picker_results_show_tags(login, club_admin, club, items_with_tags, membership):
    """Picker search results show tags as badges."""
    c = login(club_admin)
    r = c.get(reverse("items:picker_search", args=[club.slug]) + "?q=Long")
    assert r.status_code == 200
    content = r.content.decode()

    # Should show Metal and Sword badges
    assert "Metal" in content
    assert "Sword" in content


def test_picker_no_n1_for_tags(login, club_admin, club, items_with_tags, membership):
    """Picker query count does not grow with items when tags are shown."""
    from django.db import connection

    c = login(club_admin)

    with CaptureQueriesContext(connection) as ctx3:
        r = c.get(reverse("items:picker_search", args=[club.slug]) + "?q=")
        assert r.status_code == 200
    count_3 = len(ctx3.captured_queries)

    # Add 7 more items with tags
    for i in range(7):
        item = Item.objects.create(club=club, name=f"Item {i}", value_cp=100)
        item.tags.add(items_with_tags["sword"].tags.first())

    with CaptureQueriesContext(connection) as ctx10:
        r = c.get(reverse("items:picker_search", args=[club.slug]) + "?q=")
        assert r.status_code == 200
    count_10 = len(ctx10.captured_queries)

    assert count_10 <= count_3 + 2


def test_duplicate_tag_params_deduplicated(login, club_admin, club, items_with_tags, tags):
    """Duplicate tag parameters are deduplicated."""
    c = login(club_admin)

    # Same tag ID twice
    r = c.get(url("index", club) + f"?tag={tags['sword'].pk}&tag={tags['sword'].pk}")
    assert r.status_code == 200
    content = r.content.decode()

    from bs4 import BeautifulSoup

    soup = BeautifulSoup(content, "html.parser")
    names = [a.get_text(strip=True) for a in soup.select("table.wm-items-table td a")]

    # Should work same as single tag
    assert "Longsword" in names
    assert "Dagger" in names
    assert "Shield" not in names
    assert "Rope" not in names
