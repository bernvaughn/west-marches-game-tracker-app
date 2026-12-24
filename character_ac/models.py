"""What a character wears for AC, and how the sheet works AC out."""

from django.db import models
from django.db.models import Q, UniqueConstraint
from django.db.models.functions import Now
from django.utils import timezone

from accounts.scoping import ClubScopedManager
from items import armor
from ledger.models import AppendOnlyManager, AppendOnlyModel


class WornItem(models.Model):
    """An owned item the player marked "Apply to AC". The mark is not held-ness."""

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="worn_items"
    )
    item = models.ForeignKey("items.Item", on_delete=models.CASCADE, related_name="+")
    role = models.CharField(max_length=8, choices=armor.ROLES)
    by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["at", "id"]
        constraints = [
            UniqueConstraint("character", "item", name="character_ac_worn_unique_item"),
            UniqueConstraint(
                "character", condition=Q(role="armor"), name="character_ac_worn_one_armor"
            ),
            UniqueConstraint(
                "character", condition=Q(role="shield"), name="character_ac_worn_one_shield"
            ),
        ]

    def __str__(self):
        return f"{self.character}: {self.item} as {self.role}"


class CharacterAc(models.Model):
    """How a character's AC is set: by hand, or worked out from worn items and features."""

    club_path = "character__club"

    class Method(models.TextChoices):
        HAND = "hand", "By hand"
        WORKED = "worked", "Worked out"

    character = models.OneToOneField(
        "player_characters.Character", on_delete=models.CASCADE, related_name="ac_method"
    )
    method = models.CharField(
        max_length=8, choices=Method.choices, default=Method.HAND, db_default=Method.HAND
    )
    by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.character}: AC {self.method}"


class AcChange(AppendOnlyModel):
    """Append-only history of a character's AC method and worn marks."""

    club_path = "character__club"

    class Kind(models.TextChoices):
        WORKED = "worked", "Switched to worked out"
        HAND = "hand", "Switched to by hand"
        WORN = "worn", "Marked as worn"
        REMOVED = "removed", "Mark removed"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="ac_changes"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    item = models.ForeignKey(
        "items.Item", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    role = models.CharField(max_length=8, blank=True)
    by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["-at", "-id"]
        indexes = [models.Index(fields=["character", "at"], name="character_ac_change_char_at")]

    def __str__(self):
        return f"{self.character} {self.kind} at {self.at}"


class UnwornGearDismissal(models.Model):
    """A player said "I'm not wearing it" for a held item, so the notice stops asking."""

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="unworn_dismissals",
    )
    item = models.ForeignKey(
        "items.Item", on_delete=models.CASCADE, related_name="unworn_dismissals"
    )
    by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now, db_default=Now())

    objects = ClubScopedManager()

    class Meta:
        ordering = ["at", "id"]
        constraints = [
            UniqueConstraint("character", "item", name="character_ac_unworn_dismissal_unique"),
        ]

    def __str__(self):
        return f"{self.character}: not wearing {self.item}"
