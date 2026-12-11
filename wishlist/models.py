"""Wishlist: a player stars an item to mark it as a wish.

One row per character and item. The row is kept when the item leaves the
inventory, so the wish hides and returns with the item. Never touches
the ledger or the item catalogue.
"""

from django.db import models

from accounts.scoping import ClubScopedManager, ClubScopedQuerySet
from player_characters.models import Character


class WishlistQuerySet(ClubScopedQuerySet):
    def for_viewer(self, user, club):
        """Filter wishes by viewer's permissions (U17).

        - Superuser: all wishes in club
        - GM or club admin of the club: all wishes in club
        - Player: only their own characters' wishes in the club
        - No membership: none
        """
        if not user.is_authenticated:
            return self.none()

        if user.is_superuser:
            return self.for_club(club)

        membership = getattr(user, "memberships", None)
        if membership is not None:
            membership = membership.filter(club=club).first()
        if membership is None:
            return self.none()

        if membership.is_game_master or membership.is_club_admin:
            return self.for_club(club)

        # Player sees only their own characters' wishes
        return self.for_club(club).filter(character__owner=membership)


class WishlistManager(ClubScopedManager.from_queryset(WishlistQuerySet)):
    pass


class WishlistEntry(models.Model):
    """A player's wished item for a character.

    One row per character and item. The row is kept when the item leaves
    the inventory, so the wish hides and returns with the item.
    """

    club_path = "character__club"

    character = models.ForeignKey(
        Character, on_delete=models.CASCADE, related_name="wishes"
    )
    item = models.ForeignKey("items.Item", on_delete=models.CASCADE, related_name="+")
    created = models.DateTimeField(auto_now_add=True)

    objects = WishlistManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "item"], name="unique_wish_per_character_item"
            )
        ]
        ordering = ["-created", "-id"]

    def __str__(self):
        return f"{self.character}: wish {self.item}"