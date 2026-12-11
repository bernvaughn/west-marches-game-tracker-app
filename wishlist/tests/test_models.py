"""Tests for WishlistEntry model and queryset."""

import pytest
pytestmark = pytest.mark.django_db
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from accounts.models import Membership
from items.models import Item
from player_characters.models import Character
from wishlist.models import WishlistEntry
from wishlist.services import WishError, set_wish, wished_item_ids

pytestmark = pytest.mark.story("WISHLIST")


def test_unique_wish_per_character_item(character, item):
    """Only one wish per character-item pair."""
    WishlistEntry.objects.create(character=character, item=item)
    with pytest.raises(IntegrityError):
        WishlistEntry.objects.create(character=character, item=item)


def test_club_path():
    """WishlistEntry has club_path = character__club."""
    assert WishlistEntry.club_path == "character__club"


def test_for_club_works(character, item, other_club, other_player):
    """for_club filters by character's club."""
    WishlistEntry.objects.create(character=character, item=item)
    other_owner = Membership.objects.create(user=other_player, club=other_club)
    other_char = Character.objects.create(club=other_club, owner=other_owner, name="Other")
    other_item = Item.objects.create(club=other_club, name="Other Item", value_cp=100)
    WishlistEntry.objects.create(character=other_char, item=other_item)

    qs = WishlistEntry.objects.for_club(character.club)
    assert qs.count() == 1
    assert qs.first().character == character


def test_for_viewer_owner_sees_own_wishes(character, item, player, login):
    """Owner sees their own character's wishes."""
    WishlistEntry.objects.create(character=character, item=item)
    client = login(player)
    # The provider uses for_viewer with request.user and club
    qs = WishlistEntry.objects.for_viewer(player, character.club)
    assert qs.count() == 1


def test_for_viewer_other_player_sees_none(character, item, other_player):
    """Another player in same club sees none."""
    WishlistEntry.objects.create(character=character, item=item)
    qs = WishlistEntry.objects.for_viewer(other_player, character.club)
    assert qs.count() == 0


def test_for_viewer_gm_sees_all(character, item, game_master):
    """Game master sees all wishes in their club."""
    WishlistEntry.objects.create(character=character, item=item)
    qs = WishlistEntry.objects.for_viewer(game_master, character.club)
    assert qs.count() == 1


def test_for_viewer_club_admin_sees_all(character, item, club_admin):
    """Club admin sees all wishes in their club."""
    WishlistEntry.objects.create(character=character, item=item)
    qs = WishlistEntry.objects.for_viewer(club_admin, character.club)
    assert qs.count() == 1


def test_for_viewer_superuser_sees_all(character, item, site_admin):
    """Superuser sees all wishes."""
    WishlistEntry.objects.create(character=character, item=item)
    qs = WishlistEntry.objects.for_viewer(site_admin, character.club)
    assert qs.count() == 1


def test_for_viewer_no_membership_sees_none(character, item):
    """User with no membership in club sees none."""
    from accounts.models import User
    outsider = User.objects.create_user("outsider@example.com", password="pw", display_name="Outsider")
    WishlistEntry.objects.create(character=character, item=item)
    qs = WishlistEntry.objects.for_viewer(outsider, character.club)
    assert qs.count() == 0


def test_for_viewer_other_club_gm_sees_none(character, item, other_club):
    """GM of another club sees none."""
    from accounts.models import User, Membership
    other_gm = User.objects.create_user("othergm@example.com", password="pw", display_name="Other GM")
    Membership.objects.create(user=other_gm, club=other_club, is_game_master=True)
    WishlistEntry.objects.create(character=character, item=item)
    qs = WishlistEntry.objects.for_viewer(other_gm, character.club)
    assert qs.count() == 0


def test_set_wish_cross_club_rejected(character, other_club):
    """set_wish rejects item from another club."""
    other_item = Item.objects.create(club=other_club, name="Other", value_cp=100)
    with pytest.raises(WishError, match="not in the character's club"):
        set_wish(character, other_item, True)


def test_set_wish_retired_item_rejected(character, item):
    """set_wish rejects retired item."""
    item.retired = True
    item.save()
    with pytest.raises(WishError, match="retired"):
        set_wish(character, item, True)


def test_set_wish_idempotent(character, item):
    """set_wish is idempotent - multiple adds don't create duplicates."""
    set_wish(character, item, True)
    set_wish(character, item, True)
    assert WishlistEntry.objects.filter(character=character, item=item).count() == 1

    set_wish(character, item, False)
    set_wish(character, item, False)
    assert WishlistEntry.objects.filter(character=character, item=item).count() == 0


def test_wished_item_ids(character, item):
    """wished_item_ids returns correct set."""
    assert wished_item_ids(character) == set()
    WishlistEntry.objects.create(character=character, item=item)
    assert wished_item_ids(character) == {item.pk}


def test_ordering(character, item):
    """Wishes ordered by -created, -id."""
    # Create two wishes with different items
    item2 = Item.objects.create(club=character.club, name="Second", value_cp=200)
    w1 = WishlistEntry.objects.create(character=character, item=item)
    w2 = WishlistEntry.objects.create(character=character, item=item2)
    qs = list(WishlistEntry.objects.for_club(character.club).filter(character=character))
    assert qs[0] == w2  # later created first
    assert qs[1] == w1


def test_item_fk_related_name_plus():
    """Item FK uses related_name='+' so no reverse accessor."""
    from items.models import Item
    # This should not have a 'wishes' or 'wishlistentry_set' accessor
    item = Item.objects.first()
    if item:
        assert not hasattr(item, "wishlistentry_set")
        # The field should have related_name='+'
        field = WishlistEntry._meta.get_field("item")
        assert field.remote_field.related_name == "+"