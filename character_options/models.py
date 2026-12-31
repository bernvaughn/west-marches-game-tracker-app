"""Models for per-club character options: species, classes, backgrounds."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.db.models.functions import Lower

from accounts.scoping import ClubScopedManager
from character_options import effects as effect_rules
from character_options import rules
from character_options.editions import EDITION_CHOICES
from player_characters import portraits


class CharacterOption(models.Model):
    """Abstract base for club-scoped character options."""

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)ss",
    )
    name = models.CharField(max_length=60)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    edition = models.CharField(max_length=4, choices=EDITION_CHOICES, blank=True, default="")
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        abstract = True
        ordering = ["sort_order", "name"]
        constraints = [
            UniqueConstraint(
                "club",
                Lower("name"),
                name="%(app_label)s_%(class)s_unique_club_name_ci",
            ),
        ]

    def __str__(self):
        return self.name


class Species(CharacterOption):
    """Playable species for a club."""

    is_srd = models.BooleanField(default=False, db_default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)

    speed = models.PositiveSmallIntegerField(null=True, blank=True)
    usual_height_min_in = models.PositiveSmallIntegerField(null=True, blank=True)
    usual_height_max_in = models.PositiveSmallIntegerField(null=True, blank=True)
    usual_weight_min_lb = models.PositiveSmallIntegerField(null=True, blank=True)
    usual_weight_max_lb = models.PositiveSmallIntegerField(null=True, blank=True)
    sizes = models.JSONField(default=list, blank=True, db_default=[])
    speeds = models.JSONField(default=dict, blank=True, db_default={})
    portrait_set = models.CharField(max_length=32, blank=True, default="", db_default="")
    summary = models.CharField(
        "Plain line",
        max_length=120,
        blank=True,
        default="",
        db_default="",
        help_text="One short line for a player who is new to D&D.",
    )

    class Meta(CharacterOption.Meta):
        verbose_name_plural = "Species"

    @property
    def portrait_set_key(self):
        return self.portrait_set or portraits.set_key_for_name(self.name)


HIT_DICE = [(6, "d6"), (8, "d8"), (10, "d10"), (12, "d12")]


class CharacterClass(CharacterOption):
    """Character classes for a club."""

    is_srd = models.BooleanField(default=False, db_default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)
    hit_die = models.PositiveSmallIntegerField(null=True, blank=True, choices=HIT_DICE)
    summary = models.CharField(
        "Plain line",
        max_length=120,
        blank=True,
        default="",
        db_default="",
        help_text="One short line for a player who is new to D&D.",
    )

    class Meta(CharacterOption.Meta):
        pass


PROMPT_FIELDS = {
    "personality_traits": "personality_traits_prompts",
    "ideals": "ideals_prompts",
    "bonds": "bonds_prompts",
    "flaws": "flaws_prompts",
}


def split_prompts(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


class Background(CharacterOption):
    """Character backgrounds for a club."""

    is_srd = models.BooleanField(default=False, db_default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)
    summary = models.CharField(
        "Plain line",
        max_length=120,
        blank=True,
        default="",
        db_default="",
        help_text="One short line for a player who is new to D&D.",
    )

    personality_traits_prompts = models.TextField(blank=True, default="", db_default="")
    ideals_prompts = models.TextField(blank=True, default="", db_default="")
    bonds_prompts = models.TextField(blank=True, default="", db_default="")
    flaws_prompts = models.TextField(blank=True, default="", db_default="")

    class Meta(CharacterOption.Meta):
        pass

    def prompt_lines(self, field):
        return split_prompts(getattr(self, PROMPT_FIELDS[field]))


class Subclass(CharacterOption):
    """A subclass of a club's character class."""

    character_class = models.ForeignKey(
        CharacterClass, on_delete=models.CASCADE, related_name="subclasses"
    )
    description = models.TextField(max_length=rules.DESCRIPTION_MAX, blank=True)
    is_srd = models.BooleanField(default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)
    spell_list_class = models.ForeignKey(
        CharacterClass,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    plain_line = models.CharField(
        "Plain line",
        max_length=160,
        blank=True,
        default="",
        db_default="",
        help_text="One short line for a player who is new to D&D.",
    )
    rule_label = models.CharField(
        "Rule label",
        max_length=40,
        blank=True,
        default="",
        db_default="",
        help_text="The rule name shown beside the plain line.",
    )
    good_first_pick = models.BooleanField(
        "Good first pick",
        default=False,
        db_default=False,
        help_text="Mark this as a safe choice for a new player.",
    )

    class Meta(CharacterOption.Meta):
        constraints = [
            UniqueConstraint(
                "character_class",
                Lower("name"),
                "edition",
                name="character_options_subclass_unique_class_name_edition_ci",
            ),
        ]

    def clean(self):
        super().clean()
        if self.character_class_id and self.club_id:
            if self.character_class.club_id != self.club_id:
                raise ValidationError({"character_class": "The class belongs to another club."})
        if self.spell_list_class_id:
            if self.club_id and self.spell_list_class.club_id != self.club_id:
                raise ValidationError({"spell_list_class": "The class belongs to another club."})
            if self.spell_list_class_id == self.character_class_id:
                raise ValidationError(
                    {"spell_list_class": "Leave it blank to use the class's own list."}
                )


class Feat(CharacterOption):
    """A feat a character can take."""

    category = models.CharField(max_length=20, choices=rules.FEAT_CATEGORIES, default="general")
    prerequisite = models.CharField(max_length=rules.PREREQUISITE_MAX, blank=True)
    repeatable = models.BooleanField(default=False)
    description = models.TextField(max_length=rules.DESCRIPTION_MAX, blank=True)
    is_srd = models.BooleanField(default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)
    effects = models.JSONField(default=list, blank=True, db_default=[])
    effect_hints_dismissed = models.JSONField(default=list, blank=True, db_default=[])
    plain_line = models.CharField(
        "Plain line",
        max_length=160,
        blank=True,
        default="",
        db_default="",
        help_text="One short line for a player who is new to D&D.",
    )
    rule_label = models.CharField(
        "Rule label",
        max_length=40,
        blank=True,
        default="",
        db_default="",
        help_text="The rule name shown beside the plain line.",
    )
    good_first_pick = models.BooleanField(
        "Good first pick",
        default=False,
        db_default=False,
        help_text="Mark this as a safe choice for a new player.",
    )

    class Meta(CharacterOption.Meta):
        constraints = [
            UniqueConstraint(
                "club",
                Lower("name"),
                "edition",
                name="character_options_feat_unique_club_name_edition_ci",
            ),
        ]

    def clean(self):
        super().clean()
        _clean_effects(self, "feat")


def _clean_effects(instance, source_kind, state_name=""):
    """Normalize an item's effects, then raise one error for each problem."""
    instance.effects = effect_rules.normalize(instance.effects)
    messages = effect_rules.effect_errors(
        instance.effects, source_kind=source_kind, state_name=state_name
    )
    if messages:
        raise ValidationError({"effects": messages})


_SOURCE_FIELDS = ("species", "character_class", "subclass", "background")


def _one_source_q():
    branches = None
    for chosen in _SOURCE_FIELDS:
        q = Q(**{f"{chosen}__isnull": False})
        for other in _SOURCE_FIELDS:
            if other != chosen:
                q &= Q(**{f"{other}__isnull": True})
        branches = q if branches is None else branches | q
    return branches


class OptionFeature(models.Model):
    """A feature granted by a species, class, subclass or background."""

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="option_features"
    )
    species = models.ForeignKey(
        Species, null=True, blank=True, on_delete=models.CASCADE, related_name="features"
    )
    character_class = models.ForeignKey(
        CharacterClass, null=True, blank=True, on_delete=models.CASCADE, related_name="features"
    )
    subclass = models.ForeignKey(
        Subclass, null=True, blank=True, on_delete=models.CASCADE, related_name="features"
    )
    background = models.ForeignKey(
        Background, null=True, blank=True, on_delete=models.CASCADE, related_name="features"
    )
    name = models.CharField(max_length=rules.FEATURE_NAME_MAX)
    level = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(rules.LEVEL_MIN), MaxValueValidator(rules.LEVEL_MAX)],
    )
    description = models.TextField(max_length=rules.DESCRIPTION_MAX, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_srd = models.BooleanField(default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)
    grants_skills = models.JSONField(default=list, blank=True)
    grants_saves = models.JSONField(default=list, blank=True)
    grants_tools = models.JSONField(default=list, blank=True, db_default=[])
    choice_kind = models.CharField(max_length=10, choices=rules.CHOICE_KINDS, blank=True)
    choice_count = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(rules.CHOICE_COUNT_MAX)]
    )
    choice_count_kind = models.CharField(
        max_length=6, choices=rules.CHOICE_COUNT_KINDS, default="fixed", db_default="fixed"
    )
    choice_from = models.JSONField(default=list, blank=True)
    state_name = models.CharField(
        max_length=rules.STATE_NAME_MAX, blank=True, default="", db_default=""
    )
    choice_timing = models.CharField(
        max_length=10, choices=rules.CHOICE_TIMINGS, default="build", db_default="build"
    )
    class_role = models.CharField(max_length=10, choices=rules.CLASS_ROLES, default="any")
    edition = models.CharField(max_length=4, choices=EDITION_CHOICES, blank=True, default="")
    uses_kind = models.CharField(max_length=12, choices=rules.USES_KINDS, blank=True, default="")
    uses_count = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(rules.USES_MAX)]
    )
    uses_ability = models.CharField(max_length=12, blank=True, default="")
    recharge = models.CharField(max_length=14, choices=rules.RECHARGES, blank=True, default="")
    recharge_dice = models.CharField(
        max_length=rules.RECHARGE_DICE_MAX, blank=True, default="", db_default=""
    )
    restore_with = models.JSONField(default=dict, blank=True, db_default={})
    resource = models.CharField(
        max_length=24, choices=rules.RESOURCES, blank=True, default="", db_default=""
    )
    level_table = models.JSONField(default=dict, blank=True)
    formulas = models.JSONField(default=list, blank=True, db_default=[])
    effects = models.JSONField(default=list, blank=True, db_default=[])
    effect_hints_dismissed = models.JSONField(default=list, blank=True, db_default=[])
    plain_line = models.CharField(
        "Plain line",
        max_length=160,
        blank=True,
        default="",
        db_default="",
        help_text="One short line for a player who is new to D&D.",
    )
    recommended_pick = models.CharField(
        "Recommended pick",
        max_length=80,
        blank=True,
        default="",
        db_default="",
        help_text="The name of the option to suggest first.",
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = ["level", "sort_order", "name"]
        constraints = [
            CheckConstraint(
                condition=_one_source_q(), name="character_options_optionfeature_one_source"
            ),
            CheckConstraint(
                condition=Q(level__gte=rules.LEVEL_MIN, level__lte=rules.LEVEL_MAX),
                name="character_options_optionfeature_level_range",
            ),
            CheckConstraint(
                condition=Q(choice_count__lte=rules.CHOICE_COUNT_MAX),
                name="character_options_optionfeature_choice_count_max",
            ),
            CheckConstraint(
                condition=Q(uses_count__lte=rules.USES_MAX),
                name="character_options_optionfeature_uses_count_max",
            ),
            *[
                UniqueConstraint(
                    field,
                    Lower("name"),
                    "edition",
                    condition=Q(**{f"{field}__isnull": False}),
                    name=f"character_options_optionfeature_unique_{field}_name_edition_ci",
                )
                for field in _SOURCE_FIELDS
            ],
        ]

    def __str__(self):
        return self.name

    @property
    def source(self):
        """Return the one source object this feature belongs to."""
        return self.species or self.character_class or self.subclass or self.background

    def clean(self):
        super().clean()
        self.effects = effect_rules.normalize(self.effects)
        self.formulas = rules.normalize_formulas(self.formulas)
        self.recharge_dice = rules.normalize_recharge_dice(self.recharge_dice)
        source = self.source
        if source is None or not self.club_id:
            return
        errors = rules.validate_feature(
            self.club,
            source,
            {
                "name": self.name,
                "level": self.level,
                "description": self.description,
                "grants_skills": self.grants_skills,
                "grants_saves": self.grants_saves,
                "grants_tools": self.grants_tools,
                "choice_kind": self.choice_kind,
                "choice_count": self.choice_count,
                "choice_count_kind": self.choice_count_kind,
                "choice_from": self.choice_from,
                "state_name": self.state_name,
                "choice_timing": self.choice_timing,
                "class_role": self.class_role,
                "uses_kind": self.uses_kind,
                "uses_count": self.uses_count,
                "uses_ability": self.uses_ability,
                "recharge": self.recharge,
                "recharge_dice": self.recharge_dice,
                "restore_with": self.restore_with,
                "resource": self.resource,
                "level_table": self.level_table,
                "formulas": self.formulas,
                "effects": self.effects,
                "is_active": self.is_active,
            },
            instance=self,
        )
        if errors:
            raise ValidationError(errors)


class FeatureOption(models.Model):
    """One option a player can pick for a feature with choice kind option."""

    club_path = "feature__club"

    feature = models.ForeignKey(OptionFeature, on_delete=models.CASCADE, related_name="options")
    name = models.CharField(max_length=rules.OPTION_NAME_MAX)
    description = models.TextField(max_length=rules.OPTION_DESCRIPTION_MAX, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_srd = models.BooleanField(default=False, db_default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)
    effects = models.JSONField(default=list, blank=True, db_default=[])
    effect_hints_dismissed = models.JSONField(default=list, blank=True, db_default=[])
    plain_line = models.CharField(
        "Plain line",
        max_length=160,
        blank=True,
        default="",
        db_default="",
        help_text="One short line for a player who is new to D&D.",
    )
    rule_label = models.CharField(
        "Rule label",
        max_length=40,
        blank=True,
        default="",
        db_default="",
        help_text="The rule name shown beside the plain line.",
    )
    good_first_pick = models.BooleanField(
        "Good first pick",
        default=False,
        db_default=False,
        help_text="Mark this as a safe choice for a new player.",
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            UniqueConstraint(
                "feature",
                Lower("name"),
                name="character_options_featureoption_unique_feature_name_ci",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        state_name = self.feature.state_name if self.feature_id else ""
        _clean_effects(self, "option", state_name)


class CustomValueReview(models.Model):
    """One admin decision about a custom species, class or background on a sheet."""

    club_path = "club"

    class Outcome(models.TextChoices):
        ADDED = "added", "Added"
        MATCHED = "matched", "Matched"
        KEPT = "kept", "Kept"

    KIND_CHOICES = [("species", "Species"), ("classes", "Class"), ("backgrounds", "Background")]

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="custom_value_reviews"
    )
    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="custom_value_reviews",
    )
    kind = models.CharField(max_length=12, choices=KIND_CHOICES)
    proposed = models.CharField(max_length=60)
    value_key = models.CharField(max_length=60)
    outcome = models.CharField(max_length=8, choices=Outcome.choices)
    final_name = models.CharField(max_length=60, blank=True, default="", db_default="")
    species = models.ForeignKey(
        Species, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    character_class = models.ForeignKey(
        CharacterClass, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    background = models.ForeignKey(
        Background, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    prompt_dismissed = models.BooleanField(default=False, db_default=False)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created", "-id"]
        indexes = [
            models.Index(fields=["club", "kind", "outcome"], name="cvr_club_kind_outcome_idx"),
        ]

    def __str__(self):
        return f"{self.kind} {self.proposed!r}: {self.outcome}"
