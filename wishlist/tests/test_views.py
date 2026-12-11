"""Tests for WishToggleView."""

import pytest
pytestmark = pytest.mark.django_db
from django.http import Http404
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from player_characters.models import Character
from player_characters.life import mark_dead, archive
from wishlist.models import WishlistEntry
from wishlist.services import set_wish

pytestmark = pytest.mark.story("WISHLIST")


def test_toggle_add_removes_wish(login, club, character, item):
    """POST adds and second POST removes (non-HTMX redirects to next, 302)."""
    from player_characters.models import SelectedCharacter
    membership = character.owner
    SelectedCharacter.objects.update_or_create(membership=membership, defaults={"character": character})
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])

    # First POST - add
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 302, f"Status: {response.status_code}, URL: {response.url}, Content: {response.content}"
    assert WishlistEntry.objects.filter(character=character, item=item).exists(), f"No wish created. Response: {response.content}"

    # Second POST - remove
    response = c.post(url, {"wish": "0", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 302
    assert not WishlistEntry.objects.filter(character=character, item=item).exists()


def test_toggle_htmx_returns_star_partial(client, club, character, item):
    """HTMX POST returns the star partial with HX-Trigger toast."""
    client.force_login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])

    # Add via HTMX
    response = client.post(url, {"next": "/dashboard/"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Trigger" in response.headers
    assert "toast" in response.headers["HX-Trigger"]
    assert WishlistEntry.objects.filter(character=character, item=item).exists()

    # Remove via HTMX
    response = client.post(url, {"next": "/dashboard/"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Trigger" in response.headers
    assert "toast" in response.headers["HX-Trigger"]
    assert not WishlistEntry.objects.filter(character=character, item=item).exists()


def test_toggle_get_returns_405(client, club, character, item):
    """GET gives 405."""
    client.force_login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = client.get(url)
    assert response.status_code == 405


def test_toggle_external_next_fallbacks_to_item_page(client, club, character, item):
    """External next falls back to item page."""
    client.force_login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = client.post(url, {"next": "https://evil.com"}, HTTP_HX_REQUEST="false")
    # Should redirect to item detail (fallback)
    assert response.status_code == 302
    assert reverse("items:detail", args=[club.slug, item.pk]) in response.url


def test_toggle_dead_character_403(client, club, character, item, game_master):
    """Dead character gives 403."""
    mark_dead(character, by=Membership.objects.get(user=game_master, club=club))
    client.force_login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = client.post(url, {"next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 403


def test_toggle_archived_character_403(client, club, character, item, club_admin):
    """Archived character gives 403."""
    archive(character, by=Membership.objects.get(user=club_admin, club=club))
    client.force_login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = client.post(url, {"next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 403


def test_toggle_no_character_403(client, club, player):
    """No character selected gives 403."""
    # Create a character but don't select it
    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Unselected")
    item = Item.objects.create(club=club, name="Item", value_cp=100)
    client.force_login(player)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = client.post(url, {"next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 403


def test_toggle_other_club_item_404(client, club, character, other_club):
    """Another club's item gives 404 and creates no row."""
    other_item = Item.objects.create(club=other_club, name="Other", value_cp=100)
    client.force_login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, other_item.pk])
    response = client.post(url, {"next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 404
    assert not WishlistEntry.objects.filter(character=character, item=other_item).exists()


def test_item_page_renders_star_form(client, club, character, item):
    """Item page renders the star form with no style attribute."""
    client.force_login(character.owner.user)
    url = reverse("items:detail", args=[club.slug, item.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'class="wm-favorite-form wm-wish-form"' in content
    assert 'style=' not in content  # No inline style


def test_shop_stock_renders_star_form(client, club, character, item):
    """Shop stock fragment renders the star form with no style attribute."""
    from shops.models import Shop, ShopStock
    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper")
    ShopStock.objects.create(shop=shop, item=item, quantity=10)
    client.force_login(character.owner.user)
    url = reverse("shops:stock_fragment", args=[club.slug, shop.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'class="wm-favorite-form wm-wish-form"' in content
    assert 'style=' not in content  # No inline style


def test_user_without_character_sees_no_star(client, club, player, item):
    """User with no character selected sees no star."""
    # Don't create a selected character
    client.force_login(player)
    url = reverse("items:detail", args=[club.slug, item.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    # Should not contain the wish form
    assert 'class="wm-favorite-form wm-wish-form"' not in content