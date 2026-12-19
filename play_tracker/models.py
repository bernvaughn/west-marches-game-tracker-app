"""A play copy: the boxes of a sheet at one moment, plus what is spent, with its history."""

from django.db import models
from django.utils import timezone

from accounts.scoping import ClubScopedQuerySet
from ledger.models import AppendOnlyManager, AppendOnlyModel

NAME_MAX = 80
NOTES_MAX = 5000
SUMMARY_MAX = 200


class PlayCopyQuerySet(ClubScopedQuerySet):
    def live(self):
        """Skip deleted copies."""
        return self.filter(deleted_at__isnull=True)


class PlayCopy(models.Model):
    """One play copy of a character's sheet.

    ``snapshot`` is locked in at start. ``state`` holds what is spent. A delete is soft:
    it sets ``deleted_at`` so that the daily cap still counts the copy.
    """

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="play_copies"
    )
    name = models.CharField(max_length=NAME_MAX, blank=True)
    snapshot = models.JSONField(default=dict)
    state = models.JSONField(default=dict)
    notes = models.TextField(max_length=NOTES_MAX, blank=True)
    conditions = models.JSONField(default=list, blank=True)
    started_by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    started_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = PlayCopyQuerySet.as_manager()

    class Meta:
        verbose_name_plural = "play copies"
        indexes = [
            models.Index(fields=["character", "started_at"], name="play_tracker_pc_char_start")
        ]

    def __str__(self):
        return f"{self.character}: {self.display_name}"

    @property
    def display_name(self):
        """The name, or "Play copy, 18 Dec 2026" from the local start date."""
        if self.name:
            return self.name
        started = timezone.localtime(self.started_at)
        return f"Play copy, {started.day} {started:%b %Y}"

    def soft_delete(self):
        """Hide the copy and blank its notes and conditions."""
        self.deleted_at = timezone.now()
        self.notes = ""
        self.conditions = []
        self.save(update_fields=["deleted_at", "notes", "conditions", "updated_at"])


class PlayCopyChange(AppendOnlyModel):
    """Append-only history of the changes to a play copy's state."""

    club_path = "play_copy__character__club"

    class Kind(models.TextChoices):
        HP = "hp", "HP"
        TEMP_HP = "temp_hp", "Temp HP"
        SPEND = "spend", "Spend"
        RESTORE = "restore", "Restore"
        DEATH_SAVE = "death_save", "Death save"
        SHORT_REST = "short_rest", "Short rest"
        LONG_REST = "long_rest", "Long rest"
        NEW_DAY = "new_day", "New day"
        UNDO = "undo", "Undo"

    play_copy = models.ForeignKey(PlayCopy, on_delete=models.PROTECT, related_name="changes")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    box_key = models.CharField(max_length=40, blank=True)
    summary = models.CharField(max_length=SUMMARY_MAX, blank=True)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    undoes = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="undone_by"
    )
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
        indexes = [models.Index(fields=["play_copy", "at"], name="play_tracker_pcc_copy_at")]

    def __str__(self):
        return f"{self.play_copy_id} {self.kind} at {self.at}"
