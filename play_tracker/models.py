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


class RosterRow(models.Model):
    """What a GM tracks for one table row: initiative, hit points, conditions and notes.

    ``table_key`` 0 is the whole session. Else it holds the pk of a session table. A row
    belongs to a character or to a guest slot (1..4), never both. It never changes a sheet.
    """

    club_path = "session__club"

    session = models.ForeignKey(
        "play_sessions.PlaySession", on_delete=models.CASCADE, related_name="roster_rows"
    )
    table_key = models.PositiveIntegerField(default=0, db_default=0)
    character = models.ForeignKey(
        "player_characters.Character",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="roster_rows",
    )
    guest_slot = models.PositiveSmallIntegerField(null=True, blank=True)
    label = models.CharField(max_length=60, blank=True)
    initiative_roll = models.SmallIntegerField(null=True, blank=True)
    current_hp = models.SmallIntegerField(null=True, blank=True)
    conditions = models.JSONField(default=list, blank=True)
    notes = models.CharField(max_length=200, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    objects = ClubScopedQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["session", "table_key", "character"],
                condition=models.Q(character__isnull=False),
                name="roster_row_unique_character",
            ),
            models.UniqueConstraint(
                fields=["session", "table_key", "guest_slot"],
                condition=models.Q(guest_slot__isnull=False),
                name="roster_row_unique_guest",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(character__isnull=False, guest_slot__isnull=True)
                    | models.Q(character__isnull=True, guest_slot__isnull=False)
                ),
                name="roster_row_character_xor_guest",
            ),
        ]

    def __str__(self):
        return f"Roster row {self.character_id or f'g{self.guest_slot}'} ({self.session_id})"
