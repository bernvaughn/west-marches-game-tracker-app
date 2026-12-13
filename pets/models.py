"""Models for the pets app."""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Pet(models.Model):
    class Status(models.TextChoices):
        OWNED = "owned", "Owned"
        REMOVED = "removed", "Removed"
        SOLD = "sold", "Sold"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="pets",
    )
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=50)
    symbol = models.CharField(max_length=8, unique=True)
    description = models.TextField(blank=True)
    boon = models.TextField(blank=True)
    value_cp = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=False)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.OWNED,
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["character"]),
            models.Index(fields=["status"]),
            models.Index(fields=["is_active"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.kind})"

    def is_dead(self):
        return not self.is_active and self.status != self.Status.OWNED

    def is_archived(self):
        return self.status == self.Status.REMOVED


class PetHistory(models.Model):
    PET_ACTIONS = [
        ("awarded", "Awarded"),
        ("copied", "Copied"),
        ("edited", "Edited"),
        ("deleted", "Deleted"),
    ]

    pet = models.ForeignKey(Pet, on_delete=models.CASCADE, related_name="history")
    kind = models.CharField(max_length=10, choices=PET_ACTIONS)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    old_value = models.JSONField()
    new_value = models.JSONField()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["pet"]),
            models.Index(fields=["kind"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} {self.pet.name} by {self.actor}"