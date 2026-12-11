"""Tests for player-item review in \"Waiting for you\" and top bar (U160, P26)."""

import pytest
from django.urls import reverse

from accounts import approvals
from player_items.approvals import pending_player_item_reviews
from player_items.models import PlayerItem

pytestmark = [pytest.mark.story("U160"), pytest.mark.story("P26"), pytest.mark.django_db]


def _req(rf, user, club):
    """Build a request with user, club, and membership (from test_approvals_indicator.py)."""
    request = rf.get("/")
    request.user = user
    request.club = club
    request.membership = club.memberships.filter(user=user).first()
    return request


def test_provider_registered():
    """The provider is registered in the approvals registry."""
    assert approvals._providers.count(pending_player_item_reviews) == 1


def test_admin_sees_open_groups(rf, club, club_admin, character, other_player):
    """Admin with 2 open groups (3 items; two share name_key) sees count 2."""
    # Two items in group "potion" (different characters)
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    # Another character in same club with same name_key
    from accounts.models import Membership
    from player_characters.models import Character

    other_member = Membership.objects.get(user=other_player, club=club)
    other_char = Character.objects.create(club=club, owner=other_member, name="Borin")
    PlayerItem.objects.create(
        club=club, character=other_char, name="potion ", quantity=2, review=PlayerItem.Review.OPEN
    )
    # Third group: rope
    PlayerItem.objects.create(
        club=club, character=character, name="Rope", quantity=1, review=PlayerItem.Review.OPEN
    )

    items = approvals.pending_approvals(_req(rf, club_admin, club))
    labels = {a.label: a.count for a in items}
    assert labels.get("Player items to review") == 2
    # URL should be the review page
    review_item = next(a for a in items if a.label == "Player items to review")
    assert review_item.url == reverse("player_items:review", args=[club.slug])


def test_left_as_is_not_counted(rf, club, club_admin, character):
    """Items with review=left_as_is are not counted."""
    PlayerItem.objects.create(
        club=club,
        character=character,
        name="Potion",
        quantity=1,
        review=PlayerItem.Review.LEFT_AS_IS,
    )
    PlayerItem.objects.create(
        club=club,
        character=character,
        name="Rope",
        quantity=1,
        review=PlayerItem.Review.OPEN,
    )

    items = approvals.pending_approvals(_req(rf, club_admin, club))
    labels = {a.label: a.count for a in items}
    assert labels.get("Player items to review") == 1


def test_player_sees_nothing(rf, club, player, character):
    """Player (non-admin) sees no player-item review entry."""
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    items = approvals.pending_approvals(_req(rf, player, club))
    labels = {a.label for a in items}
    assert "Player items to review" not in labels


def test_game_master_sees_nothing(rf, club, game_master, character):
    """Game master (non-admin) sees no player-item review entry."""
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    items = approvals.pending_approvals(_req(rf, game_master, club))
    labels = {a.label for a in items}
    assert "Player items to review" not in labels


def test_zero_count_shows_nothing(rf, club, club_admin):
    """Count of 0 shows nothing (registry drops count 0)."""
    items = approvals.pending_approvals(_req(rf, club_admin, club))
    labels = {a.label for a in items}
    assert "Player items to review" not in labels


def test_other_club_not_counted(rf, club, other_club, club_admin, character):
    """Items from another club do not count."""
    PlayerItem.objects.create(
        club=club,
        character=character,
        name="Potion",
        quantity=1,
        review=PlayerItem.Review.OPEN,
    )
    # Create item in other_club
    from accounts.models import Membership, User
    from player_characters.models import Character

    other_user = User.objects.create_user(
        "other_admin@example.com", password="pw", display_name="Other Admin"
    )
    other_member = Membership.objects.create(user=other_user, club=other_club, is_club_admin=True)
    other_char = Character.objects.create(club=other_club, owner=other_member, name="OtherChar")
    PlayerItem.objects.create(
        club=other_club,
        character=other_char,
        name="Potion",
        quantity=5,
        review=PlayerItem.Review.OPEN,
    )

    items = approvals.pending_approvals(_req(rf, club_admin, club))
    labels = {a.label: a.count for a in items}
    assert labels.get("Player items to review") == 1


def test_desk_shows_entry_for_admin(client, club, club_admin, character):
    """Club home page shows 'Player items to review' with link for admin."""
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    client.force_login(club_admin)
    resp = client.get(reverse("club_home", args=[club.slug]))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "Player items to review" in html
    assert reverse("player_items:review", args=[club.slug]) in html


def test_desk_no_entry_for_player(client, club, player, character):
    """Player does not see session desk (redirected) so no entry."""
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    client.force_login(player)
    resp = client.get(reverse("club_home", args=[club.slug]), follow=True)
    assert resp.status_code == 200
    html = resp.content.decode()
    # Player is redirected to dashboard, no session desk
    assert "wm-session-desk" not in html


def test_desk_no_entry_for_game_master(client, club, game_master, character):
    """Game master does not see player-item review entry (not admin)."""
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    client.force_login(game_master)
    resp = client.get(reverse("club_home", args=[club.slug]))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "Player items to review" not in html


def test_top_bar_shows_badge_for_admin(client, club, club_admin, character):
    """Top bar shows approvals-total badge for admin with open items."""
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    client.force_login(club_admin)
    resp = client.get(reverse("club_home", args=[club.slug]))
    html = resp.content.decode()
    assert "approvals-total" in html
    assert ">1<" in html or "1</span>" in html


def test_menu_label_uses_shared_count(club, login, club_admin, character):
    """Menu label still reads 'Review player items (N)' using shared count."""
    PlayerItem.objects.create(
        club=club, character=character, name="Potion", quantity=1, review=PlayerItem.Review.OPEN
    )
    PlayerItem.objects.create(
        club=club, character=character, name="Rope", quantity=1, review=PlayerItem.Review.OPEN
    )
    c = login(club_admin)
    body = c.get(reverse("player_items:review", args=[club.slug])).content.decode()
    assert "Review player items (2)" in body
