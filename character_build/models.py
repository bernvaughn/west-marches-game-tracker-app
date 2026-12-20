"""Per-character build state: picks, pick history and manual proficiency marks."""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.utils import timezone

from accounts.scoping import ClubScopedManager
from character_options import effects as effect_rules
from character_options import rules
from core import dice
from ledger.models import AppendOnlyManager, AppendOnlyModel


class CharacterChoice(models.Model):
    """One pick a character made for a feature slot. At most one value is set.

    A parts-only row has no value. It stores parts for a feature with no choice kind.
    """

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
    parts = models.JSONField(default=dict, blank=True, db_default={})
    pre_automation = models.BooleanField(default=False, db_default=False)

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
                    | (
                        Q(skill="")
                        & Q(feat__isnull=True, option__isnull=True, subclass__isnull=True)
                    )
                ),
                name="character_build_choice_at_most_one_value",
            ),
        ]

    def __str__(self):
        return f"{self.character}: {self.value_text()}"

    def value_text(self):
        """Return the picked value as display text."""
        if self.skill:
            return rules.choice_key_label(self.skill)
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


class ClubAbilityRules(models.Model):
    """A club's ability score methods, point buy budget and roll formula."""

    club_path = "club"

    club = models.OneToOneField(
        "accounts.Club", on_delete=models.CASCADE, related_name="ability_rules"
    )
    roll_on = models.BooleanField(default=True, db_default=True)
    array_on = models.BooleanField(default=True, db_default=True)
    point_buy_on = models.BooleanField(default=True, db_default=True)
    free_on = models.BooleanField(default=True, db_default=True)
    point_buy_budget = models.PositiveSmallIntegerField(default=27, db_default=27)
    roll_formula = models.CharField(max_length=20, default="4d6kh3", db_default="4d6kh3")

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "club ability rules"
        constraints = [
            CheckConstraint(
                condition=Q(roll_on=True)
                | Q(array_on=True)
                | Q(point_buy_on=True)
                | Q(free_on=True),
                name="character_build_abilityrules_one_method",
            ),
            CheckConstraint(
                condition=Q(point_buy_budget__lte=54),
                name="character_build_abilityrules_budget",
            ),
        ]

    def __str__(self):
        return f"Ability rules of {self.club}"

    def clean(self):
        super().clean()
        try:
            dice.parse(self.roll_formula)
        except dice.FormulaError as error:
            raise ValidationError({"roll_formula": str(error)}) from error


class AbilityRoll(AppendOnlyModel):
    """One roll of six ability scores. Kept for good."""

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="ability_rolls"
    )
    formula = models.CharField(max_length=20)
    results = models.JSONField(default=list, db_default=[])
    totals = models.JSONField(default=list, db_default=[])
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
            models.Index(fields=["character", "at"], name="character_build_ar_char_at"),
        ]

    def __str__(self):
        return f"{self.character} rolled {self.formula} at {self.at}"


class NewCharacterRoll(models.Model):
    """A roll a member made on the new-character form, before the character exists.

    A member has at most one open roll. The character takes it when it is saved.
    """

    club_path = "membership__club"

    membership = models.ForeignKey(
        "accounts.Membership", on_delete=models.CASCADE, related_name="+"
    )
    formula = models.CharField(max_length=20)
    results = models.JSONField(default=list, db_default=[])
    totals = models.JSONField(default=list, db_default=[])
    at = models.DateTimeField(default=timezone.now)
    character = models.OneToOneField(
        "player_characters.Character",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="+",
    )

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            UniqueConstraint(
                fields=["membership"],
                condition=Q(character__isnull=True),
                name="character_build_ncr_one_open",
            )
        ]

    def __str__(self):
        return f"{self.membership} rolled {self.formula} at {self.at}"


class AbilityScoreChange(AppendOnlyModel):
    """Append-only history of a character's ability score method and base scores."""

    club_path = "character__club"

    class Action(models.TextChoices):
        SET = "set", "Set"
        CHANGED = "changed", "Changed"
        UNDONE = "undone", "Undone"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.PROTECT,
        related_name="ability_score_changes",
    )
    action = models.CharField(max_length=10, choices=Action.choices)
    old_method = models.CharField(max_length=10, blank=True, default="", db_default="")
    new_method = models.CharField(max_length=10, blank=True, default="", db_default="")
    old_scores = models.JSONField(default=dict, db_default={})
    new_scores = models.JSONField(default=dict, db_default={})
    roll = models.ForeignKey(
        AbilityRoll, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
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
            models.Index(fields=["character", "at"], name="character_build_asc_char_at"),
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


class NumberAdjustment(models.Model):
    """A hand-set plus or minus on one sheet number. One row for each number."""

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="number_adjustments",
    )
    target = models.CharField(max_length=30)
    key = models.CharField(max_length=30, blank=True)
    amount = models.SmallIntegerField()
    note = models.CharField(max_length=rules.NOTE_MAX)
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
        ordering = ["target", "key"]
        constraints = [
            UniqueConstraint(
                "character", "target", "key", name="character_build_adj_unique_number"
            ),
            CheckConstraint(condition=~Q(amount=0), name="character_build_adj_amount_not_zero"),
        ]

    def __str__(self):
        return f"{self.character}: {self.target} {self.key} {self.amount:+d}"

    def clean(self):
        super().clean()
        target = effect_rules.TARGETS.get(self.target)
        if target is None:
            raise ValidationError({"target": "Unknown target."})
        if target.keys:
            if self.key not in target.keys:
                raise ValidationError({"key": f"Unknown {target.label.lower()} key."})
        elif target.source_keys:
            if not self.key or len(self.key) > 30:
                raise ValidationError({"key": "Name the item this number is for."})
        elif self.key:
            raise ValidationError({"key": "This target has no key."})
        limit = effect_rules.ADJUSTMENT_MAX
        if not self.amount or not -limit <= self.amount <= limit:
            raise ValidationError({"amount": f"The adjustment is -{limit} to {limit}, not 0."})
        if not 1 <= len((self.note or "").strip()) <= rules.NOTE_MAX:
            raise ValidationError({"note": f"A note of 1 to {rules.NOTE_MAX} characters."})


class NumberAdjustmentChange(AppendOnlyModel):
    """Append-only history of a character's number adjustments."""

    club_path = "character__club"

    class Action(models.TextChoices):
        SET = "set", "Set"
        CHANGED = "changed", "Changed"
        CLEARED = "cleared", "Cleared"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.PROTECT,
        related_name="number_adjustment_changes",
    )
    target = models.CharField(max_length=30)
    key = models.CharField(max_length=30, blank=True)
    action = models.CharField(max_length=10, choices=Action.choices)
    old_amount = models.SmallIntegerField(null=True, blank=True)
    new_amount = models.SmallIntegerField(null=True, blank=True)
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
            models.Index(fields=["character", "at"], name="character_build_nac_char_at"),
        ]

    def __str__(self):
        return f"{self.character} {self.action} {self.target} at {self.at}"


class HitPointLevel(models.Model):
    """The hit points of one class level. The first level of the first class has no row."""

    club_path = "character__club"

    class Method(models.TextChoices):
        HAND = "hand", "Entered by hand"
        FIXED = "fixed", "Fixed value"
        ROLLED = "rolled", "Rolled"
        SET = "set", "Set by a person"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="hit_point_levels",
    )
    character_class = models.ForeignKey(
        "character_options.CharacterClass", on_delete=models.PROTECT, related_name="+"
    )
    class_level = models.PositiveSmallIntegerField()
    method = models.CharField(max_length=10, choices=Method.choices)
    die = models.PositiveSmallIntegerField(null=True, blank=True)
    value = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.CharField(max_length=rules.NOTE_MAX, blank=True, db_default="")
    by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["character_id", "character_class_id", "class_level"]
        constraints = [
            UniqueConstraint(
                "character",
                "character_class",
                "class_level",
                name="character_build_hpl_unique",
            ),
            CheckConstraint(
                condition=Q(class_level__gte=1, class_level__lte=20),
                name="character_build_hpl_level_range",
            ),
        ]

    def __str__(self):
        return f"{self.character}: {self.character_class_id} level {self.class_level}"


class HitPointChange(AppendOnlyModel):
    """Append-only history of a character's hit points by level."""

    club_path = "character__club"

    class Action(models.TextChoices):
        SET = "set", "Set"
        CLEARED = "cleared", "Cleared"
        REMOVED = "removed", "Removed with a level"
        HAND_REPLACED = "hand_replaced", "Hand-entered number replaced"
        HAND_RESTORED = "hand_restored", "Hand-entered number restored"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.PROTECT,
        related_name="hit_point_changes",
    )
    character_class = models.ForeignKey(
        "character_options.CharacterClass",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    class_name = models.CharField(max_length=100, blank=True)
    class_level = models.PositiveSmallIntegerField(null=True, blank=True)
    action = models.CharField(max_length=15, choices=Action.choices)
    old_method = models.CharField(max_length=10, blank=True, db_default="")
    new_method = models.CharField(max_length=10, blank=True, db_default="")
    old_value = models.PositiveSmallIntegerField(null=True, blank=True)
    new_value = models.PositiveSmallIntegerField(null=True, blank=True)
    old_max_hp = models.PositiveIntegerField(null=True, blank=True)
    new_max_hp = models.PositiveIntegerField(null=True, blank=True)
    note = models.CharField(max_length=rules.NOTE_MAX, blank=True, db_default="")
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
            models.Index(fields=["character", "at"], name="character_build_hpc_char_at"),
        ]

    def __str__(self):
        return f"{self.character} {self.action} at {self.at}"


class HitPointRule(models.Model):
    """A club's rule for choosing hit points at level up."""

    club_path = "club"

    class Method(models.TextChoices):
        FIXED = "fixed", "Fixed value"
        ROLL = "roll", "Roll"
        BOTH = "both", "Either"

    club = models.OneToOneField(
        "accounts.Club", on_delete=models.CASCADE, related_name="hit_point_rule"
    )
    method = models.CharField(
        max_length=10, choices=Method.choices, default=Method.BOTH, db_default=Method.BOTH
    )

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.club_id}: {self.method}"
