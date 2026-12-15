"""Per-character build state: picks, pick history and manual proficiency marks."""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.utils import timezone

from accounts.scoping import ClubScopedManager
from character_options import rules
from ledger.models import AppendOnlyManager, AppendOnlyModel


class CharacterChoice(models.Model):
    """One pick a character made for a feature slot. Exactly one value is set."""

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="build_choices"
    )
    feature = models.ForeignKey(
        "character_options.OptionFeature",
        on_delete=models.PROTECT,
        related_name="character_choices",
    )
    slot = models.PositiveSmallIntegerField(default=0)
    skill = models.CharField(max_length=30, blank=True)
    feat = models.ForeignKey(
        "character_options.Feat",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="character_choices",
    )
    option = models.ForeignKey(
        "character_options.FeatureOption",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="character_choices",
    )
    subclass = models.ForeignKey(
        "character_options.Subclass",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="character_choices",
    )
    note = models.CharField(max_length=rules.NOTE_MAX, blank=True)
    chosen_by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    chosen_at = models.DateTimeField(default=timezone.now)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["feature_id", "slot"]
        constraints = [
            UniqueConstraint(
                "character", "feature", "slot", name="character_build_choice_unique_slot"
            ),
            CheckConstraint(
                condition=(
                    (
                        ~Q(skill="")
                        & Q(feat__isnull=True, option__isnull=True, subclass__isnull=True)
                    )
                    | (
                        Q(skill="")
                        & Q(feat__isnull=False, option__isnull=True, subclass__isnull=True)
                    )
                    | (
                        Q(skill="")
                        & Q(feat__isnull=True, option__isnull=False, subclass__isnull=True)
                    )
                    | (
                        Q(skill="")
                        & Q(feat__isnull=True, option__isnull=True, subclass__isnull=False)
                    )
                ),
                name="character_build_choice_one_value",
            ),
        ]

    def __str__(self):
        return f"{self.character}: {self.value_text()}"

    def value_text(self):
        """Return the picked value as display text."""
        if self.skill:
            return rules.skill_label(self.skill)
        picked = self.feat or self.option or self.subclass
        return picked.name if picked else ""


class DeferredChoice(models.Model):
    """A pending slot the player put off. Not pick history; the build ignores it."""

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="deferred_choices"
    )
    feature = models.ForeignKey(
        "character_options.OptionFeature", on_delete=models.CASCADE, related_name="+"
    )
    slot = models.PositiveSmallIntegerField(default=0)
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
            UniqueConstraint(
                "character", "feature", "slot", name="character_build_deferred_unique_slot"
            ),
        ]

    def __str__(self):
        return f"{self.character}: deferred {self.feature_id}/{self.slot}"


class CharacterChoiceChange(AppendOnlyModel):
    """Append-only history of a character's picks."""

    club_path = "character__club"

    class Action(models.TextChoices):
        MADE = "made", "Made"
        CHANGED = "changed", "Changed"
        CLEARED = "cleared", "Cleared"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="choice_changes"
    )
    feature = models.ForeignKey(
        "character_options.OptionFeature",
        on_delete=models.PROTECT,
        related_name="choice_changes",
    )
    slot = models.PositiveSmallIntegerField(default=0)
    action = models.CharField(max_length=10, choices=Action.choices)
    old_value = models.CharField(max_length=200, blank=True)
    new_value = models.CharField(max_length=200, blank=True)
    note = models.CharField(max_length=rules.NOTE_MAX, blank=True)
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
        indexes = [
            models.Index(fields=["character", "at"], name="character_build_cc_char_at"),
        ]

    def __str__(self):
        return f"{self.character} {self.action} at {self.at}"


class ProficiencyMark(models.Model):
    """A manual proficiency for what the app does not model."""

    club_path = "character__club"

    class Kind(models.TextChoices):
        SKILL = "skill", "Skill"
        SAVE = "save", "Saving throw"

    class Level(models.TextChoices):
        PROFICIENT = "proficient", "Proficient"
        EXPERTISE = "expertise", "Expertise"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="proficiency_marks",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    key = models.CharField(max_length=30)
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.PROFICIENT)
    note = models.CharField(max_length=rules.NOTE_MAX, blank=True)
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
        ordering = ["kind", "key"]
        constraints = [
            UniqueConstraint(
                "character", "kind", "key", name="character_build_mark_unique_character_key"
            ),
            CheckConstraint(
                condition=~Q(kind="save", level="expertise"),
                name="character_build_mark_save_proficient_only",
            ),
        ]

    def __str__(self):
        return f"{self.character}: {self.kind} {self.key}"

    def clean(self):
        super().clean()
        valid = rules.SKILL_KEYS if self.kind == self.Kind.SKILL else rules.SAVE_KEYS
        if self.key not in valid:
            raise ValidationError({"key": f"Unknown {self.kind} key."})
        if self.kind == self.Kind.SAVE and self.level == self.Level.EXPERTISE:
            raise ValidationError({"level": "A saving throw cannot have expertise."})
