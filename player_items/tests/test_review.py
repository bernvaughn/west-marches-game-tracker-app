"""Tests for the player-item review page (U160).

Covers grouping (case/spacing insensitive), totals and holder counts, the
"leave as is" action, the Club Admin menu count, and club-admin-only access.
"""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from player_characters.models import Character
from player_items.models import PlayerItem

pytestmark = [pytest.mark.story("U160"), pytest.mark.django_db]


# --- helpers -------------------------------------------------------------


def review_url(club):
    return reverse("player_items:review", args=[club.slug])


def leave_as_is_url(club):
    return reverse("player_items:leave_as_is", args=[club.slug])


def make_item(club, character, name="Sword", quantity=1, review="open"):
    return PlayerItem.objects.create(
        club=club, character=character, name=name, quantity=quantity, review=review
    )


@pytest.fixture
def other_character(club, other_player):
    owner = club.memberships.get(user=other_player)
    return Character.objects.create(club=club, owner=owner, name="Borin")


# --- permissions ---------------------------------------------------------


def test_club_admin_can_review(club, login, club_admin):
    c = login(club_admin)
    assert c.get(review_url(club)).status_code == 200


def test_player_cannot_review(club, login, player, character):
    c = login(player)
    assert c.get(review_url(club)).status_code == 403


def test_game_master_cannot_review(club, login, game_master):
    c = login(game_master)
    assert c.get(review_url(club)).status_code == 403


def test_other_player_cannot_review(club, login, other_player):
    c = login(other_player)
    assert c.get(review_url(club)).status_code == 403


# --- grouping: case and spacing insensitive ------------------------------


def test_grouping_ignores_case_and_spacing(club, login, club_admin, character, other_character):
    """Names that differ only by case/spacing share one name_key group."""
    make_item(club, character, "Potion", 2)
    make_item(club, character, "potion ", 3)
    make_item(club, other_character, "POTION", 1)
    make_item(club, character, "Rope", 1)

    c = login(club_admin)
    body = c.get(review_url(club)).content.decode()

    # One group for the three potion entries: total 6, two holders.
    assert "Potion" in body
    assert "6" in body
    assert "Rope" in body
    # Only two groups shown (potion + rope).
    assert body.count("Leave as is") == 2


def test_holder_count_per_group(club, login, club_admin, character, other_character):
    make_item(club, character, "Potion", 2)
    make_item(club, other_character, "Potion", 3)
    make_item(club, character, "Potion", 1)

    c = login(club_admin)
    body = c.get(review_url(club)).content.decode()

    assert "Potion" in body
    assert "6" in body
    assert "2" in body  # two holders (character + other_character)


# --- leave as is ---------------------------------------------------------


def test_leave_as_is_hides_group(club, login, club_admin, character):
    make_item(club, character, "Potion", 2)
    make_item(club, character, "Rope", 1)

    c = login(club_admin)
    group = PlayerItem.objects.for_club(club).filter(name_key="potion").first()
    assert group is not None

    r = c.post(leave_as_is_url(club), {"name_key": "potion"})
    assert r.status_code == 302
    assert r["Location"] == review_url(club)

    # Item is now left_as_is, not deleted or renamed.
    item = PlayerItem.objects.for_club(club).get(name="Potion")
    assert item.review == "left_as_is"
    assert item.name == "Potion"

    # Group no longer appears on the review page.
    body = c.get(review_url(club)).content.decode()
    assert "Potion" not in body
    assert "Rope" in body


# --- menu count ----------------------------------------------------------


def test_admin_menu_shows_open_group_count(club, login, club_admin, character, other_character):
    make_item(club, character, "Potion", 2)
    make_item(club, other_character, "Rope", 1)

    c = login(club_admin)
    body = c.get(review_url(club)).content.decode()

    # Two open groups -> label shows count of 2.
    assert "Review player items (2)" in body


# --- accessibility and phone tap targets ---------------------------------


def test_row_checkboxes_have_aria_label_and_label_wrapper(
    club, login, club_admin, character, other_character
):
    """Every row checkbox has aria-label with item name and sits in a label."""
    make_item(club, character, "Potion", 2)
    make_item(club, other_character, "Rope", 1)

    c = login(club_admin)
    body = c.get(review_url(club)).content.decode()
    soup = BeautifulSoup(body, "html.parser")

    boxes = soup.select('input[name="name_keys"]')
    assert len(boxes) == 2

    labels = {box.get("aria-label") for box in boxes}
    assert "Select Potion" in labels
    assert "Select Rope" in labels

    for box in boxes:
        assert box.find_parent("label") is not None
        assert "wm-check-tap" in box.find_parent("label").get("class", [])


def test_select_all_checkbox_has_wm_check_tap_wrapper(club, login, club_admin, character):
    """Select-all checkbox keeps its id and gets the wm-check-tap wrapper."""
    make_item(club, character, "Potion", 2)

    c = login(club_admin)
    body = c.get(review_url(club)).content.decode()
    soup = BeautifulSoup(body, "html.parser")

    select_all = soup.select_one("#select-all")
    assert select_all is not None
    assert "wm-check-sm" in select_all.get("class", [])
    label = select_all.find_parent("label")
    assert label is not None
    assert "wm-check-tap" in label.get("class", [])


def test_sort_headings_have_aria_sort_and_title(
    club, login, club_admin, character, other_character
):
    """Sorted column has aria-sort; all sort links have title='Sort by ...'."""
    make_item(club, character, "Potion", 2)
    make_item(club, other_character, "Rope", 1)

    c = login(club_admin)

    # Default: sort=name, dir=asc -> Name column has aria-sort="ascending"
    body = c.get(review_url(club)).content.decode()
    soup = BeautifulSoup(body, "html.parser")

    name_th = soup.select_one('th a[href*="sort=name"]').find_parent("th")
    assert name_th.get("aria-sort") == "ascending"

    # Every sort link has a title starting with "Sort by"
    sort_links = soup.select("a.wm-sort-link")
    for link in sort_links:
        assert link.get("title", "").startswith("Sort by ")

    # Sort by quantity desc -> quantity column has aria-sort="descending"
    body = c.get(review_url(club) + "?sort=quantity&dir=desc").content.decode()
    soup = BeautifulSoup(body, "html.parser")
    qty_th = soup.select_one('th a[href*="sort=quantity"]').find_parent("th")
    assert qty_th.get("aria-sort") == "descending"

    # Only the active column has aria-sort
    for th in soup.select("th[aria-sort]"):
        assert th.select_one('a[href*="sort=quantity"]') is not None


def test_merge_help_text_and_aria_describedby(club, login, club_admin, character, other_character):
    """Page shows help text and merge button references it via aria-describedby."""
    make_item(club, character, "Potion", 2)
    make_item(club, other_character, "Rope", 1)

    c = login(club_admin)
    body = c.get(review_url(club)).content.decode()
    soup = BeautifulSoup(body, "html.parser")

    # Help text present
    assert "Tick two or more items to merge." in body
    help_p = soup.select_one("#merge-help")
    assert help_p is not None

    # Merge button has aria-describedby pointing to help text
    merge_btn = soup.select_one("#merge-selected-btn")
    assert merge_btn.get("aria-describedby") == "merge-help"


def test_sort_links_urlencode_filter_q(club, login, club_admin, character, other_character):
    """Sort links URL-encode the q parameter when it contains special chars."""
    make_item(club, character, "Potion & Oil", 2)
    make_item(club, other_character, "Rope", 1)

    c = login(club_admin)
    # Filter with an ampersand in the query
    body = c.get(review_url(club) + "?q=Potion+%26+Oil").content.decode()
    soup = BeautifulSoup(body, "html.parser")

    sort_links = soup.select("a.wm-sort-link")
    for link in sort_links:
        href = link.get("href", "")
        assert "q=Potion+%26+Oil" in href or "q=Potion%20%26%20Oil" in href


def test_existing_elements_preserved_for_js(club, login, club_admin, character, other_character):
    """Critical ids and classes for player_items_review.js remain unchanged."""
    make_item(club, character, "Potion", 2)
    make_item(club, other_character, "Rope", 1)

    c = login(club_admin)
    body = c.get(review_url(club)).content.decode()
    soup = BeautifulSoup(body, "html.parser")

    # id="select-all" still exists
    assert soup.select_one("#select-all") is not None
    # .group-checkbox class still on row checkboxes
    boxes = soup.select(".group-checkbox")
    assert len(boxes) == 2
    # id="merge-selected-btn" still exists
    assert soup.select_one("#merge-selected-btn") is not None
    # form id="review-form" still exists
    assert soup.select_one("#review-form") is not None
