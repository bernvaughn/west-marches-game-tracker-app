import pytest
from django.contrib.messages import get_messages
from django.db import IntegrityError
from django.urls import reverse

from ledger.models import LedgerEntry
from ledger.services import Line, record
from player_characters.favorites import FavoriteError, favorite_item_ids, set_favorite
from player_characters.models import FavoriteItem
from tests.html_utils import strip_tokens

pytestmark = [pytest.mark.django_db]


@pytest.fixture
def owned(character, item):
    """Character owns 5 of the item."""
    record(character, "award", [Line(item=item, quantity=5), Line(coins=100)])
    return character


def favorite_url(club, character, item):
    return reverse("characters:favorite", args=[club.slug, character.pk, item.pk])


def sheet_url(club, character):
    return reverse("characters:detail", args=[club.slug, character.pk])


def flash_messages(response):
    """Return the list of flash message strings queued on the response's request."""
    return [str(m) for m in get_messages(response.wsgi_request)]


# --- model helpers --------------------------------------------------------


def test_favorite_item_ids_returns_set(owned, item):
    FavoriteItem.objects.create(character=owned, item=item)
    assert favorite_item_ids(owned) == {item.pk}


def test_set_favorite_adds_row(owned, item, player):
    set_favorite(owned, item, True)
    assert FavoriteItem.objects.filter(character=owned, item=item).exists()


def test_set_favorite_removes_row(owned, item, player):
    FavoriteItem.objects.create(character=owned, item=item)
    set_favorite(owned, item, False)
    assert not FavoriteItem.objects.filter(character=owned, item=item).exists()


def test_set_favorite_idempotent_on(owned, item, player):
    set_favorite(owned, item, True)
    set_favorite(owned, item, True)
    assert FavoriteItem.objects.filter(character=owned, item=item).count() == 1


def test_set_favorite_idempotent_off(owned, item, player):
    set_favorite(owned, item, False)
    set_favorite(owned, item, False)
    assert FavoriteItem.objects.filter(character=owned, item=item).count() == 0


def test_unique_constraint(owned, item):
    FavoriteItem.objects.create(character=owned, item=item)
    with pytest.raises(IntegrityError):
        FavoriteItem.objects.create(character=owned, item=item)


def test_favorite_cross_club_rejected(owned, item, foreign_character):
    """Item from another club raises FavoriteError."""
    with pytest.raises(FavoriteError):
        set_favorite(owned, foreign_character, True)


def test_favorite_per_character_isolation(owned, item, player, second_character):
    """Starring on character A does not star on character B."""
    record(second_character, "award", [Line(item=item, quantity=1)])
    set_favorite(owned, item, True)
    assert FavoriteItem.objects.filter(character=owned, item=item).exists()
    assert not FavoriteItem.objects.filter(character=second_character, item=item).exists()


# --- view: toggle ---------------------------------------------------------


def test_owner_can_star(club, login, player, owned, item):
    c = login(player)
    r = c.post(favorite_url(club, owned, item), {"favorite": "1"})
    assert r.status_code == 302
    assert r["Location"] == sheet_url(club, owned) + "?tab=inventory#sheet-inventory"
    assert FavoriteItem.objects.filter(character=owned, item=item).exists()
    assert any("Starred" in m for m in flash_messages(r))


def test_owner_can_unstar(club, login, player, owned, item):
    FavoriteItem.objects.create(character=owned, item=item)
    c = login(player)
    r = c.post(favorite_url(club, owned, item), {"favorite": "0"})
    assert r.status_code == 302
    assert not FavoriteItem.objects.filter(character=owned, item=item).exists()
    assert any("Unstarred" in m for m in flash_messages(r))


def test_post_same_state_twice_is_idempotent(club, login, player, owned, item):
    c = login(player)
    c.post(favorite_url(club, owned, item), {"favorite": "1"})
    c.post(favorite_url(club, owned, item), {"favorite": "1"})
    assert FavoriteItem.objects.filter(character=owned, item=item).count() == 1


def test_htmx_post_returns_204_with_hx_redirect(club, login, player, owned, item):
    c = login(player)
    r = c.post(favorite_url(club, owned, item), {"favorite": "1"}, HTTP_HX_REQUEST="true")
    assert r.status_code == 204
    assert r["HX-Redirect"] == sheet_url(club, owned) + "?tab=inventory#sheet-inventory"


def test_get_returns_405(club, login, player, owned, item):
    c = login(player)
    assert c.get(favorite_url(club, owned, item)).status_code == 405


# --- permissions ----------------------------------------------------------


@pytest.mark.parametrize("who", ["game_master", "club_admin", "site_admin"])
def test_privileged_can_toggle(club, login, request, owned, item, who):
    c = login(request.getfixturevalue(who))
    r = c.post(favorite_url(club, owned, item), {"favorite": "1"})
    assert r.status_code == 302
    assert FavoriteItem.objects.filter(character=owned, item=item).exists()


def test_other_player_cannot_toggle(club, login, other_player, owned, item):
    c = login(other_player)
    assert c.post(favorite_url(club, owned, item), {"favorite": "1"}).status_code == 403
    assert FavoriteItem.objects.count() == 0


def test_anonymous_cannot_toggle(club, client, owned, item):
    assert client.post(favorite_url(club, owned, item), {"favorite": "1"}).status_code == 302
    assert FavoriteItem.objects.count() == 0


def test_other_club_item_is_404(club, login, player, owned, item, foreign_member):
    c = login(foreign_member)
    assert c.post(favorite_url(club, owned, item), {"favorite": "1"}).status_code == 404
    assert FavoriteItem.objects.count() == 0


def test_unowned_item_is_404(club, login, player, character, item):
    c = login(player)
    assert c.post(favorite_url(club, character, item), {"favorite": "1"}).status_code == 404
    assert FavoriteItem.objects.count() == 0


def test_archived_character_can_toggle(club, login, player, character, item, game_master):
    """Archived characters can still toggle favorites (display preference)."""
    from accounts.models import Membership
    from player_characters.life import archive

    gm = Membership.objects.get(club=club, user=game_master)
    archive(character, by=gm)
    record(character, "award", [Line(item=item, quantity=1)])
    c = login(player)
    r = c.post(favorite_url(club, character, item), {"favorite": "1"})
    assert r.status_code == 302
    assert FavoriteItem.objects.filter(character=character, item=item).exists()


# --- order on sheet -------------------------------------------------------


def test_favorite_rows_appear_first(club, login, player, owned, item, third_item, fourth_item):
    """Starred items are listed first, in name order."""
    record(owned, "award", [Line(item=third_item, quantity=1), Line(item=fourth_item, quantity=1)])
    # item=Rope, third_item=Bow, fourth_item=Cloak (alphabetical: Bow, Cloak, Rope)
    # Star the last one alphabetically (Cloak)
    set_favorite(owned, fourth_item, True)
    body = strip_tokens(login(player).get(sheet_url(club, owned)))
    # Find positions of item names in the HTML
    pos_cloak = body.index(fourth_item.name)
    pos_rope = body.index(item.name)
    pos_bow = body.index(third_item.name)
    # Favorite (Cloak) first, then Bow, then Rope (alphabetical within groups)
    assert pos_cloak < pos_bow < pos_rope


def test_multiple_favorites_keep_name_order(
    club, login, player, owned, item, third_item, fourth_item
):
    """Multiple starred items keep name order inside the favorite group."""
    record(owned, "award", [Line(item=third_item, quantity=1), Line(item=fourth_item, quantity=1)])
    set_favorite(owned, item, True)  # Rope
    set_favorite(owned, fourth_item, True)  # Cloak
    body = strip_tokens(login(player).get(sheet_url(club, owned)))
    pos_rope = body.index(item.name)
    pos_cloak = body.index(fourth_item.name)
    pos_bow = body.index(third_item.name)
    # Both Cloak and Rope are favorites, alphabetical: Cloak, Rope
    # Bow is not favorite, comes after
    assert pos_cloak < pos_rope < pos_bow


def test_favorite_appears_above_player_written_entry(club, login, player, owned, item):
    """A starred item appears above player-written entries."""
    from player_items.models import PlayerItem

    PlayerItem.objects.create(character=owned, name="Player Sword", quantity=1, club=club)
    set_favorite(owned, item, True)
    body = strip_tokens(login(player).get(sheet_url(club, owned)))
    pos_item = body.index(item.name)
    pos_player = body.index("Player Sword")
    assert pos_item < pos_player


def test_context_has_favorite_rows_and_other_rows(club, login, player, owned, item, third_item):
    record(owned, "award", [Line(item=third_item, quantity=1)])
    set_favorite(owned, item, True)
    resp = login(player).get(sheet_url(club, owned), {"tab": "inventory"})
    ctx = resp.context
    assert "favorite_rows" in ctx
    assert "other_rows" in ctx
    assert len(ctx["favorite_rows"]) == 1
    assert ctx["favorite_rows"][0]["item"].pk == item.pk
    assert ctx["favorite_rows"][0]["is_favorite"] is True
    assert len(ctx["other_rows"]) == 1
    assert ctx["other_rows"][0]["item"].pk == third_item.pk
    assert ctx["other_rows"][0]["is_favorite"] is False
    # rows still present for backward compat
    assert "rows" in ctx
    assert len(ctx["rows"]) == 2


# --- hide and return ------------------------------------------------------


def test_favorite_hides_and_returns(club, login, player, owned, item):
    set_favorite(owned, item, True)
    record(owned, "adjustment", [Line(item=item, quantity=-5)])
    body = login(player).get(sheet_url(club, owned)).content.decode()
    # Item row should not appear in inventory table (but item name may appear in ledger)
    assert f"inventory-row-{item.pk}" not in body
    assert FavoriteItem.objects.filter(character=owned, item=item).count() == 1
    # POST to favorite view returns 404 when character owns none of the item
    r = login(player).post(favorite_url(club, owned, item), {"favorite": "1"})
    assert r.status_code == 404
    record(owned, "award", [Line(item=item, quantity=3)])
    body = login(player).get(sheet_url(club, owned)).content.decode()
    assert f"inventory-row-{item.pk}" in body
    # Favorite still there
    assert FavoriteItem.objects.filter(character=owned, item=item).count() == 1


def test_partial_stack_change_keeps_favorite(club, login, player, owned, item):
    set_favorite(owned, item, True)
    record(owned, "adjustment", [Line(item=item, quantity=-2)])
    assert FavoriteItem.objects.get(character=owned, item=item)


# --- club scope -----------------------------------------------------------


def test_club_scope_on_manager(owned, item, foreign_character):
    FavoriteItem.objects.create(character=owned, item=item)
    FavoriteItem.objects.create(character=foreign_character, item=item)
    club = owned.club
    qs = FavoriteItem.objects.for_club(club)
    assert qs.count() == 1
    assert qs.first().character == owned


# --- accessible name ------------------------------------------------------


def test_sheet_contains_aria_label_for_favorite(club, login, player, owned, item):
    """The sheet HTML contains aria-label with the item name."""
    body = login(player).get(sheet_url(club, owned)).content.decode()
    assert f'aria-label="Actions for {item.name}"' in body
    assert "Favourite</button>" in body
    assert 'aria-pressed="false"' in body


def test_sheet_contains_aria_label_for_unfavorite(club, login, player, owned, item):
    """After starring: aria-label flips to Unfavourite with aria-pressed=true."""
    FavoriteItem.objects.create(character=owned, item=item)
    body = login(player).get(sheet_url(club, owned)).content.decode()
    assert "Remove favourite</button>" in body
    assert 'aria-pressed="true"' in body


# --- ledger untouched -----------------------------------------------------


def test_ledger_untouched_by_toggles(club, login, player, owned, item):
    before = LedgerEntry.objects.count()
    c = login(player)
    c.post(favorite_url(club, owned, item), {"favorite": "1"})
    c.post(favorite_url(club, owned, item), {"favorite": "0"})
    assert LedgerEntry.objects.count() == before


# --- admin ----------------------------------------------------------------


def test_admin_changelist_loads(admin_client, club, character, item):
    FavoriteItem.objects.create(character=character, item=item)
    url = reverse("admin:player_characters_favoriteitem_changelist")
    r = admin_client.get(url)
    assert r.status_code == 200
    assert character.name in r.content.decode()
    assert item.name in r.content.decode()
