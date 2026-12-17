from django.db import models
from django.db.models.functions import Now

from accounts.scoping import ClubScopedManager


class CharacterAchievement(models.Model):
    """One achievement a character earned by a rule (key set) or got from a GM (key blank)."""

    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="achievements")
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="achievements"
    )
    key = models.CharField(max_length=60, blank=True, default="", db_default="")
    title = models.CharField(max_length=60, blank=True, default="", db_default="")
    note = models.CharField(max_length=200, blank=True, default="", db_default="")
    # No db_default: the table is new, so no earlier release inserts rows, and SQLite
    # cannot store a plain date default. Code always sets this.
    earned_on = models.DateField()
    given_by = models.ForeignKey(
        "accounts.Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    backfilled = models.BooleanField(default=False, db_default=False)
    created = models.DateTimeField(auto_now_add=True, db_default=Now())

    objects = ClubScopedManager()

    class Meta:
        ordering = ["earned_on", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["character", "key"],
                condition=~models.Q(key=""),
                name="achievements_unique_character_key",
            )
        ]
        indexes = [models.Index(fields=["club", "earned_on"], name="achievements_club_earned_idx")]

    def __str__(self):
        return f"{self.display_title} ({self.character_id})"

    @property
    def display_title(self):
        if self.title:
            return self.title
        from .rules import get_rule

        rule = get_rule(self.key)
        return rule.title if rule else self.key


class AchievementState(models.Model):
    """Which rule keys a character has been checked against. Drives silent backfill."""

    club_path = "character__club"

    character = models.OneToOneField(
        "player_characters.Character", on_delete=models.CASCADE, related_name="achievement_state"
    )
    known_rules = models.JSONField(default=list, blank=True, db_default=[])

    objects = ClubScopedManager()

    def __str__(self):
        return f"Achievement state of {self.character_id}"
