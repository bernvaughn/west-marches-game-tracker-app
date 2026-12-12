"""Tests for spell scroll import functionality."""
import pytest

from django.urls import reverse
from django.contrib.auth import login

from items.models import Item, ItemTag
from items.rarety import Rarity
from items.magic_types import MagicType
from items.views.spell_scrolls import SpellScrollView


@pytest.fixture
def admin_client(client):
    admin_user = User.objects.create_superuser(username="admin", email="admin@example.com", password="password")
    client.force_login(admin_user)
    return client


def test_page_load(admin_client):
    response = admin_client.get(reverse("items:spell_scrolls"))
    assert response.status_code == 200
    assert "spell scrolls" in response.content.decode()


def test_permission_checks(admin_client):
    response = admin_client.get(reverse("items:spell_scrolls"))
    assert response.status_code == 403


def test_form_validation(admin_client):
    admin_client.force_login(username="admin")
    response = admin_client.get(reverse("items:spell_scrolls"))
    assert response.status_code == 200
    assert response.context["levels"] == [0, 1, 2, 3]
    expected_prices = [
        "300",
        "500",
        "2000",
        "10000",
    ]
    for i, expected_price in enumerate(expected_prices):
        assert str(expected_price) in response.context["prices"][i]


def test_successful_import(admin_client):
    admin_client.force_login(username="admin")
    club = Item.objects.create_club("Test Club")
    post_data = {
        "spell_levels": [0, 1, 2, 3],
        "price_0": 300,
        "price_1": 500,
        "price_2": 2000,
        "price_3": 10000,
    }
    response = admin_client.post(reverse("items:spell_scrolls"), post_data)
    assert response.status_code == 302  # Redirect
    items = Item.objects.filter(club=club).filter(name__startswith="Spell Scroll:")
    assert items.count() == 4  # One for each level 0-3
    spell_scroll_tag = ItemTag.objects.filter(club=club, name="spell scroll").first()
    assert spell_scroll_tag is not None
    for level in [0, 1, 2, 3]:
        level_tag = ItemTag.objects.filter(club=club, name=f"level {level}").first()
        assert level_tag is not None


def test_duplicate_names_skipped(admin_client):
    admin_client.force_login(username="admin")
    club = Item.objects.create_club("Test Club")
    Item.objects.create(
        club=club,
        name="Spell Scroll: Duplicate Name",
        no_starting_equipment=True,
    )
    post_data = {
        "spell_levels": [0, 1, 2, 3],
        "price_0": 300,
        "price_1": 500,
        "price_2": 2000,
        "price_3": 10000,
    }
    response = admin_client.post(reverse("items:spell_scrolls"), post_data)
    assert response.status_code == 302  # Redirect
    items = Item.objects.filter(club=club).filter(name__startswith="Spell Scroll:")
    assert items.count() == 4  # No new item created


def test_tags_reused(admin_client):
    admin_client.force_login(username="admin")
    club = Item.objects.create_club("Test Club")
    ItemTag.objects.create(club=club, name="spell scroll")
    post_data = {
        "spell_levels": [0, 1, 2, 3],
        "price_0": 300,
        "price_1": 500,
        "price_2": 2000,
        "price_3": 10000,
    }
    response = admin_client.post(reverse("items:spell_scrolls"), post_data)
    assert response.status_code == 302  # Redirect
    spell_scroll_tag_after = ItemTag.objects.filter(club=club, name="spell scroll").first()
    assert spell_scroll_tag_after is not None
    level_0_tag = ItemTag.objects.filter(club=club, name="level 0").first()
    assert level_0_tag is not None
    assert level_0_tag == ItemTag.objects.get(club=club, name="level 0")  # Same object