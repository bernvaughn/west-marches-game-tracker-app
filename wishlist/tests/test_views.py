"""Tests for WishToggleView."""

import pytest
from django.urls import reverse

from accounts.models import Membership, User
from items.models import Item
from player_characters.life import archive, mark_dead
from player_characters.models import SelectedCharacter
from wishlist.models import WishlistEntry

pytestmark = [pytest.mark.django_db, pytest.mark.story("WISHLIST")]


def _select_character(membership, character):
    """Helper to set the selected character for a membership."""
    SelectedCharacter.objects.update_or_create(
        membership=membership, defaults={"character": character}
    )


def test_toggle_add_removes_wish(login, club, character, item):
    """POST adds and second POST removes (non-HTMX redirects to next, 302)."""
    _select_character(character.owner, character)
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])

    # First POST - add
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 302
    assert WishlistEntry.objects.filter(character=character, item=item).exists()

    # Second POST - remove
    response = c.post(url, {"wish": "0", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 302
    assert not WishlistEntry.objects.filter(character=character, item=item).exists()


def test_toggle_htmx_returns_star_partial(login, club, character, item):
    """HTMX POST returns the star partial with HX-Trigger toast."""
    _select_character(character.owner, character)
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])

    # Add via HTMX
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Trigger" in response.headers
    assert "toast" in response.headers["HX-Trigger"]
    assert WishlistEntry.objects.filter(character=character, item=item).exists()
    # Verify the HTMX response contains the updated form
    content = response.content.decode()
    assert 'class="wm-favorite-form wm-wish-form"' in content
    assert 'aria-pressed="true"' in content
    assert 'name="wish" value="0"' in content
    assert 'name="next" value="/dashboard/"' in content

    # Remove via HTMX
    response = c.post(url, {"wish": "0", "next": "/dashboard/"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Trigger" in response.headers
    assert "toast" in response.headers["HX-Trigger"]
    assert not WishlistEntry.objects.filter(character=character, item=item).exists()
    # Verify the HTMX response contains the updated form
    content = response.content.decode()
    assert 'class="wm-favorite-form wm-wish-form"' in content
    assert 'aria-pressed="false"' in content
    assert 'name="wish" value="1"' in content
    assert 'name="next" value="/dashboard/"' in content


def test_toggle_get_returns_405(login, club, character, item):
    """GET gives 405."""
    _select_character(character.owner, character)
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = c.get(url)
    assert response.status_code == 405


def test_toggle_external_next_fallbacks_to_item_page(login, club, character, item):
    """External next falls back to item page."""
    _select_character(character.owner, character)
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = c.post(url, {"wish": "1", "next": "https://evil.com"}, HTTP_HX_REQUEST="false")
    # Should redirect to item detail (fallback)
    assert response.status_code == 302
    assert reverse("items:detail", args=[club.slug, item.pk]) in response.url


def test_toggle_http_next_on_secure_request_falls_back(login, club, character, item):
    """An http next on an HTTPS request falls back to the item page."""
    _select_character(character.owner, character)
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = c.post(
        url,
        {"wish": "1", "next": "http://testserver/elsewhere/"},
        HTTP_HX_REQUEST="false",
        secure=True,
    )
    assert response.status_code == 302
    assert reverse("items:detail", args=[club.slug, item.pk]) in response.url


def test_toggle_dead_character_403(login, club, character, item, game_master):
    """Dead character gives 403."""
    _select_character(character.owner, character)
    mark_dead(character, by=Membership.objects.get(user=game_master, club=club))
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 403


def test_toggle_archived_character_403(login, club, character, item, club_admin):
    """Archived character gives 403."""
    _select_character(character.owner, character)
    archive(character, by=Membership.objects.get(user=club_admin, club=club))
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 403


def test_toggle_no_character_403(login, club, player, item):
    """No character selected gives 403."""
    # Use a user with no characters by creating a new membership
    new_user = User.objects.create_user("nochar@example.com", password="pw", display_name="NoChar")
    Membership.objects.create(user=new_user, club=club)
    c = login(new_user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 403


def test_toggle_other_club_item_404(login, club, character, other_club):
    """Another club's item gives 404 and creates no row."""
    _select_character(character.owner, character)
    other_item = Item.objects.create(club=other_club, name="Other", value_cp=100)
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, other_item.pk])
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="false")
    assert response.status_code == 404
    assert not WishlistEntry.objects.filter(character=character, item=other_item).exists()


def test_item_page_renders_star_form(login, club, character, item):
    """Item page renders the star form with no style attribute."""
    _select_character(character.owner, character)
    c = login(character.owner.user)
    url = reverse("items:detail", args=[club.slug, item.pk])
    response = c.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    assert 'class="wm-favorite-form wm-wish-form"' in content
    assert "style=" not in content  # No inline style


def test_shop_stock_renders_star_form(login, club, character, item):
    """Shop stock fragment renders the star form with no style attribute."""
    from django.utils import timezone

    from shops.models import Rotation, Shop, ShopStock

    _select_character(character.owner, character)
    today = timezone.localdate()
    shop = Shop.objects.create(club=club, name="Test Shop", keeper_name="Keeper", sell_percent=50)
    rotation = Rotation.objects.create(
        club=club, name="Test Rotation", open_date=today, close_date=None
    )
    rotation.shops.add(shop)
    ShopStock.objects.create(shop=shop, item=item, quantity=10)

    c = login(character.owner.user)
    url = reverse("shops:stock_fragment", args=[club.slug, shop.pk])
    response = c.get(url + "?view=table")
    assert response.status_code == 200
    content = response.content.decode()
    assert 'class="wm-favorite-form wm-wish-form"' in content
    assert "style=" not in content  # No inline style


def test_toggle_htmx_returns_star_partial_with_wish_param(login, club, character, item):
    """HTMX POST with wish param returns the star partial."""
    _select_character(character.owner, character)
    c = login(character.owner.user)
    url = reverse("wishlist:toggle", args=[club.slug, item.pk])

    # Add via HTMX with wish=1
    response = c.post(url, {"wish": "1", "next": "/dashboard/"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Trigger" in response.headers
    assert "toast" in response.headers["HX-Trigger"]
    assert WishlistEntry.objects.filter(character=character, item=item).exists()


def test_user_without_character_sees_no_star(client, club, item):
    """User with no character selected sees no star."""
    # Create a user with no characters
    new_user = User.objects.create_user("nochar@example.com", password="pw", display_name="NoChar")
    Membership.objects.create(user=new_user, club=club)
    client.force_login(new_user)
    url = reverse("items:detail", args=[club.slug, item.pk])
    response = client.get(url)
    assert response.status_code == 200
    content = response.content.decode()
    # Should not contain the wish form
    assert 'class="wm-favorite-form wm-wish-form"' not in content
