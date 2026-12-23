"""Spell records, a character's spell picks and the history of those picks."""

import re

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint
from django.db.models.functions import Lower
from django.utils import timezone

from accounts.scoping import ClubScopedManager
from character_options import rules
from character_options.editions import covers
from character_options.models import CharacterOption
from core import dice
from ledger.models import AppendOnlyManager, AppendOnlyModel

SCHOOLS = [
    ("abjuration", "Abjuration"),
    ("conjuration", "Conjuration"),
    ("divination", "Divination"),
    ("enchantment", "Enchantment"),
    ("evocation", "Evocation"),
    ("illusion", "Illusion"),
    ("necromancy", "Necromancy"),
    ("transmutation", "Transmutation"),
]
DAMAGE_TYPES = rules.DAMAGE_TYPES
ATTACKS = [("melee", "Melee spell attack"), ("ranged", "Ranged spell attack")]
SCALING_BY = [("character_level", "Character level"), ("slot_level", "Slot level")]
LISTS = [("cantrip", "Cantrip"), ("spell", "Spell")]

GRANTED_SPELL_DELETE_MESSAGE = "A feature grants this spell. Turn it off instead."

LEVEL_MAX = 9
DICE_COUNT_MAX = 40
DICE_BONUS_MAX = 99
DAMAGE_DICE_RE = re.compile(r"^(\d{1,2})d(\d{1,3})([+-]\d{1,2})?$")


def damage_dice_error(text):
    """Return the problem with a damage formula such as ``8d6+2``, or None when valid.

    ``core.dice.parse`` caps a roll at 30, so it refuses ``8d6``. A spell has its own limits:
    1 to 40 dice of a standard die and a bonus of 0 to 99. Blank is valid. Pass the text
    with spaces removed and in lower case.
    """
    if not text:
        return None
    match = DAMAGE_DICE_RE.match(text)
    if match is None:
        return "Write damage like 8d6 or 2d8+3."
    count, sides, bonus = int(match[1]), int(match[2]), match[3]
    if not 1 <= count <= DICE_COUNT_MAX:
        return f"Use 1 to {DICE_COUNT_MAX} dice."
    if sides not in dice.SIDES:
        return "The die is one of " + ", ".join(f"d{s}" for s in dice.SIDES) + "."
    if bonus is not None and abs(int(bonus)) > DICE_BONUS_MAX:
        return f"The bonus is at most {DICE_BONUS_MAX}."
    return None


class Spell(CharacterOption):
    """A spell a club keeps. Only the name and the level are required."""

    level = models.PositiveSmallIntegerField(validators=[MaxValueValidator(LEVEL_MAX)])
    school = models.CharField(max_length=14, choices=SCHOOLS, blank=True, default="", db_default="")
    casting_time = models.CharField(max_length=200, blank=True, default="", db_default="")
    range = models.CharField(max_length=100, blank=True, default="", db_default="")
    verbal = models.BooleanField(default=False, db_default=False)
    somatic = models.BooleanField(default=False, db_default=False)
    material = models.CharField(max_length=300, blank=True, default="", db_default="")
    duration = models.CharField(max_length=100, blank=True, default="", db_default="")
    concentration = models.BooleanField(default=False, db_default=False)
    ritual = models.BooleanField(default=False, db_default=False)
    classes = models.ManyToManyField(
        "character_options.CharacterClass", blank=True, related_name="spells"
    )
    attack = models.CharField(max_length=6, choices=ATTACKS, blank=True, default="", db_default="")
    save_ability = models.CharField(
        max_length=12,
        choices=[(key, label) for key, _short, label in rules.ABILITIES],
        blank=True,
        default="",
        db_default="",
    )
    damage_dice = models.CharField(max_length=20, blank=True, default="", db_default="")
    damage_type = models.CharField(
        max_length=14, choices=DAMAGE_TYPES, blank=True, default="", db_default=""
    )
    description = models.TextField(max_length=6000, blank=True, default="", db_default="")
    scaling_by = models.CharField(
        max_length=15, choices=SCALING_BY, blank=True, default="", db_default=""
    )
    scaling_table = models.JSONField(default=dict, blank=True, db_default={})
    scaling_text = models.TextField(max_length=1000, blank=True, default="", db_default="")
    is_srd = models.BooleanField(default=False, db_default=False)
    srd_edited = models.BooleanField(default=False, db_default=False)

    class Meta(CharacterOption.Meta):
        constraints = [
            UniqueConstraint(
                "club",
                Lower("name"),
                "edition",
                name="spells_spell_unique_club_name_edition_ci",
            ),
            CheckConstraint(
                condition=Q(level__gte=0, level__lte=LEVEL_MAX), name="spells_spell_level_0_to_9"
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        self.damage_dice = (self.damage_dice or "").replace(" ", "").lower()
        message = damage_dice_error(self.damage_dice)
        if message:
            errors["damage_dice"] = message
        table = self.scaling_table or {}
        message = rules._level_table_errors(table)
        if message:
            errors["scaling_table"] = message
        elif table and not self.scaling_by:
            errors["scaling_by"] = "Say what the scaling table follows."
        if self.save_ability and self.save_ability not in rules.ABILITY_KEYS:
            errors["save_ability"] = "Unknown ability."
        if errors:
            raise ValidationError(errors)


def clean_classes(club, classes):
    """Raise ``ValidationError`` for a class that belongs to another club.

    A many-to-many value is not set when ``Spell.clean`` runs, so a form calls this.
    """
    club_id = getattr(club, "pk", club)
    if any(c.club_id != club_id for c in classes):
        raise ValidationError({"classes": "A class must belong to this club."})


class FeatureSpell(models.Model):
    """A spell granted by a species or subclass feature or one of its options."""

    club_path = "feature__club"

    feature = models.ForeignKey(
        "character_options.OptionFeature", on_delete=models.CASCADE, related_name="spell_grants"
    )
    option = models.ForeignKey(
        "character_options.FeatureOption",
        on_delete=models.CASCADE,
        related_name="spell_grants",
        null=True,
        blank=True,
    )
    spell = models.ForeignKey(Spell, on_delete=models.PROTECT, related_name="grants")
    level = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(rules.LEVEL_MIN), MaxValueValidator(rules.LEVEL_MAX)],
        db_default=rules.LEVEL_MIN,
    )
    always_prepared = models.BooleanField(default=True, db_default=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["level", "spell__level", "spell__name"]
        constraints = [
            UniqueConstraint(
                fields=["feature", "spell"],
                condition=Q(option__isnull=True),
                name="spells_featurespell_unique_feature_grant",
            ),
            UniqueConstraint(
                fields=["option", "spell"],
                condition=Q(option__isnull=False),
                name="spells_featurespell_unique_option_grant",
            ),
            CheckConstraint(
                condition=Q(level__gte=rules.LEVEL_MIN, level__lte=rules.LEVEL_MAX),
                name="spells_featurespell_level_range",
            ),
        ]

    def __str__(self):
        return f"{self.feature}: {self.spell}"

    def clean(self):
        super().clean()
        errors = {}
        feature = getattr(self, "feature", None)
        spell = getattr(self, "spell", None)
        option = getattr(self, "option", None)
        if feature is not None:
            if feature.subclass_id is None and feature.species_id is None:
                errors["feature"] = "Choose a subclass or species feature."
            if option is not None and option.feature_id != feature.pk:
                errors["option"] = "Choose an option of this feature."
            if feature.species_id is not None and not self.always_prepared:
                errors["always_prepared"] = "A species grant is always prepared."
            if isinstance(self.level, int) and self.level < feature.level:
                errors["level"] = "The grant cannot start before the feature's level."
            if spell is not None:
                if spell.club_id != feature.club_id:
                    errors["spell"] = "Choose a spell from the feature's club."
                elif not covers(spell.edition, feature.edition):
                    errors["spell"] = "Choose a spell that covers the feature's edition."
        if errors:
            raise ValidationError(errors)


class CharacterSpell(models.Model):
    """A spell a character picked for one casting source."""

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="spell_picks"
    )
    spell = models.ForeignKey(Spell, on_delete=models.PROTECT, related_name="picks")
    source_key = models.CharField(max_length=30)
    list = models.CharField(max_length=7, choices=LISTS)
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
        ordering = ["spell__level", "spell__name"]
        constraints = [
            UniqueConstraint(
                "character", "spell", "source_key", name="spells_characterspell_unique_pick"
            ),
        ]
        indexes = [models.Index(fields=["character"], name="spells_cspell_char")]

    def __str__(self):
        return f"{self.character}: {self.spell}"


class CharacterSpellChange(AppendOnlyModel):
    """Append-only history of a character's spell picks."""

    club_path = "character__club"

    class Action(models.TextChoices):
        ADDED = "added", "Added"
        REMOVED = "removed", "Removed"
        CLEARED = "cleared", "Cleared"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="spell_changes"
    )
    spell = models.ForeignKey(
        Spell, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    spell_name = models.CharField(max_length=60)
    source_label = models.CharField(max_length=60, blank=True)
    action = models.CharField(max_length=10, choices=Action.choices)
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
        indexes = [models.Index(fields=["character", "at"], name="spells_scc_char_at")]

    def __str__(self):
        return f"{self.character} {self.action} {self.spell_name} at {self.at}"


class SpellSwapOffer(models.Model):
    """One spell swap a character earned by gaining a class level."""

    club_path = "character__club"

    POOLS = [("cantrip", "Cantrip"), ("spell", "Spell"), ("any", "Cantrip or spell")]
    STATES = [("open", "Open"), ("used", "Used"), ("skipped", "Skipped")]

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="spell_swap_offers"
    )
    source_key = models.CharField(max_length=30)
    source_label = models.CharField(max_length=60)
    class_level = models.PositiveSmallIntegerField()
    pool = models.CharField(max_length=7, choices=POOLS)
    state = models.CharField(max_length=7, choices=STATES, default="open", db_default="open")
    created_at = models.DateTimeField(default=timezone.now)
    closed_by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    closed_at = models.DateTimeField(null=True, blank=True)
    removed_name = models.CharField(max_length=60, blank=True, default="", db_default="")
    added_name = models.CharField(max_length=60, blank=True, default="", db_default="")

    objects = ClubScopedManager()

    class Meta:
        ordering = ["created_at", "id"]
        constraints = [
            UniqueConstraint(
                "character",
                "source_key",
                "class_level",
                "pool",
                name="spells_swapoffer_unique_offer",
            ),
        ]
        indexes = [models.Index(fields=["character", "state"], name="spells_swapoffer_char_state")]

    def __str__(self):
        return (
            f"{self.character}: {self.source_label} {self.class_level} {self.pool} ({self.state})"
        )
