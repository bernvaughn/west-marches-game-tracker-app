"""Pets: a character's pet records and their append-only history.

A character can have any number of pets, but at most one active owned pet.
Pets are not items, so they stay out of shops, stalls, quests and inventory.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from accounts.scoping import ClubScopedManager
from ledger.models import AppendOnlyManager, AppendOnlyModel

NAME_MAX = 80
KIND_MAX = 80
SYMBOL_MAX = 8
BOON_MAX = 300


class Pet(models.Model):
    """A pet owned by one character; at most one active owned pet per character."""

    class Status(models.TextChoices):
        OWNED = "owned", "Owned"
        REMOVED = "removed", "Removed"
        SOLD = "sold", "Sold"

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.PROTECT,
        related_name="pets",
    )
    name = models.CharField(max_length=NAME_MAX)
    kind = models.CharField(max_length=KIND_MAX)
    symbol = models.CharField(max_length=SYMBOL_MAX)
    description = models.TextField(blank=True)
    boon = models.CharField(max_length=BOON_MAX, blank=True)
    value_cp = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=False)
    shown_to_others = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OWNED)
    sale_coins_cp = models.PositiveIntegerField(null=True, blank=True)
    sale_percent = models.PositiveSmallIntegerField(null=True, blank=True)
    sale_entry = models.OneToOneField(
        "ledger.LedgerEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["character"],
                condition=Q(is_active=True, status="owned"),
                name="pets_one_active_per_character",
            ),
            models.CheckConstraint(
                condition=Q(is_active=False) | Q(status="owned"),
                name="pets_active_implies_owned",
            ),
            models.CheckConstraint(
                condition=~Q(status="sold")
                | Q(sale_coins_cp__isnull=False, sale_percent__isnull=False),
                name="pets_sold_has_sale_fields",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        self.name = self.name.strip() if self.name else self.name
        self.kind = self.kind.strip() if self.kind else self.kind
        if not self.name:
            raise ValidationError({"name": "Name cannot be blank."})
        if not self.kind:
            raise ValidationError({"kind": "Kind cannot be blank."})


class PetHistory(AppendOnlyModel):
    """Append-only log of changes to a pet. Rows cannot be updated or deleted."""

    class Kind(models.TextChoices):
        AWARDED = "awarded", "Awarded"
        COPIED = "copied", "Copied"
        RENAMED = "renamed", "Renamed"
        EDITED = "edited", "Edited"
        ACTIVATED = "activated", "Activated"
        DEACTIVATED = "deactivated", "Deactivated"
        SHOWN = "shown", "Shown"
        HIDDEN = "hidden", "Hidden"
        REASSIGNED = "reassigned", "Reassigned"
        REMOVED = "removed", "Removed"
        SOLD = "sold", "Sold"

    club_path = "pet__character__club"

    pet = models.ForeignKey(
        "pets.Pet",
        on_delete=models.PROTECT,
        related_name="history",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True)
    old_value = models.JSONField(null=True, blank=True)
    new_value = models.JSONField(null=True, blank=True)

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["created", "pk"]

    def __str__(self):
        return f"{self.pet} {self.kind}"
