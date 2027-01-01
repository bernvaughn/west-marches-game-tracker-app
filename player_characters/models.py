from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from accounts.scoping import ClubScopedManager, ClubScopedQuerySet
from character_options.editions import CLUB_EDITION_CHOICES, club_edition
from ledger.models import AppendOnlyManager, AppendOnlyModel
from player_characters import portraits

ABILITIES = [
    ("strength", "STR", "Strength"),
    ("dexterity", "DEX", "Dexterity"),
    ("constitution", "CON", "Constitution"),
    ("intelligence", "INT", "Intelligence"),
    ("wisdom", "WIS", "Wisdom"),
    ("charisma", "CHA", "Charisma"),
]

# The six abilities split into two labelled groups, Physical then Mental.
# Flattening the groups must keep the ABILITIES order (STR, DEX, CON, INT, WIS, CHA).
# A test enforces this; no model field, migration or saved value changes come with it.
ABILITY_GROUPS = [
    ("Physical", ["strength", "dexterity", "constitution"]),
    ("Mental", ["intelligence", "wisdom", "charisma"]),
]


OTHER = "Other"

PRONOUNS_CHOICES = [
    ("he/him", "he/him"),
    ("she/her", "she/her"),
    ("they/them", "they/them"),
]

ALIGNMENT_CHOICES = [
    ("Chaotic Evil", "Chaotic Evil"),
    ("Chaotic Good", "Chaotic Good"),
    ("Chaotic Neutral", "Chaotic Neutral"),
    ("Lawful Evil", "Lawful Evil"),
    ("Lawful Good", "Lawful Good"),
    ("Lawful Neutral", "Lawful Neutral"),
    ("Neutral Evil", "Neutral Evil"),
    ("Neutral Good", "Neutral Good"),
    ("True Neutral", "True Neutral"),
]


def _ability_field():
    return models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(30)],
        help_text="Optional. Whole number from 1 to 30. Blank until the player chooses a score.",
    )


class CharacterQuerySet(ClubScopedQuerySet):
    def not_archived(self):
        """Characters that are not archived."""
        return self.filter(archived_at__isnull=True)

    def present(self):
        """Characters whose owner has not been deactivated."""
        return self.exclude(owner__deactivated_at__isnull=False)

    def living(self):
        """Characters that are not dead (regardless of archive state)."""
        return self.filter(died_on__isnull=True)

    def dead(self):
        """Characters that are dead (regardless of archive state)."""
        return self.filter(died_on__isnull=False)


CharacterManager = models.Manager.from_queryset(CharacterQuerySet)


PERSONALITY_FIELDS = ("personality_traits", "ideals", "bonds", "flaws")


class Character(models.Model):
    club_path = "club"

    class AbilityMethod(models.TextChoices):
        ROLL = "roll", "Roll"
        ARRAY = "array", "Standard array"
        POINT_BUY = "point_buy", "Point buy"
        FREE = "free", "Free entry"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="characters")
    owner = models.ForeignKey(
        "accounts.Membership", on_delete=models.PROTECT, related_name="characters"
    )
    name = models.CharField(max_length=200)
    rules_edition = models.CharField(
        "Rules edition",
        max_length=4,
        choices=CLUB_EDITION_CHOICES,
        blank=True,
        default="",
        db_default="",
    )
    level = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text="Optional. Whole number from 1.",
    )
    starting_level = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Level when the character was made. Set at the first level-up in play.",
    )
    char_class = models.CharField("Class", max_length=60, blank=True)
    species = models.CharField(max_length=60, blank=True)
    size = models.CharField(max_length=10, blank=True, default="", db_default="")
    background = models.CharField(
        max_length=60,
        blank=True,
        help_text="Character background (e.g., Acolyte, Soldier)",
    )
    species_option = models.ForeignKey(
        "character_options.Species",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="characters",
    )
    class_option = models.ForeignKey(
        "character_options.CharacterClass",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="characters",
    )
    background_option = models.ForeignKey(
        "character_options.Background",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="characters",
    )
    alignment = models.CharField(max_length=60, blank=True)
    pronouns = models.CharField(max_length=60, blank=True)
    portrait = models.CharField(
        "Portrait",
        max_length=32,
        blank=True,
        default="",
        db_default="",
    )
    portrait_color = models.CharField(
        "Portrait color",
        max_length=16,
        choices=portraits.COLOR_CHOICES,
        default=portraits.DEFAULT_COLOR,
        db_default=portraits.DEFAULT_COLOR,
    )
    ability_method = models.CharField(
        "Ability score method",
        max_length=10,
        choices=AbilityMethod.choices,
        blank=True,
        default="",
        db_default="",
        help_text="How the six stored scores were made. Blank means entered by hand.",
    )
    strength = _ability_field()
    dexterity = _ability_field()
    constitution = _ability_field()
    intelligence = _ability_field()
    wisdom = _ability_field()
    charisma = _ability_field()
    armor_class = models.PositiveSmallIntegerField(
        "AC",
        null=True,
        blank=True,
        validators=[MaxValueValidator(40)],
        help_text="Optional. Whole number from 0 to 40.",
    )
    max_hp = models.PositiveIntegerField(
        "Max HP",
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text="Optional. Whole number from 1.",
    )
    carrying_capacity_lb = models.PositiveIntegerField(
        "Carrying capacity (lb)",
        null=True,
        blank=True,
        help_text="Manual override for carrying capacity in pounds. Blank uses 15 × Strength.",
    )
    perception_bonus = models.SmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(-20), MaxValueValidator(30)],
        help_text="Optional. May be negative. Passive Perception is 10 plus this.",
    )
    xp = models.PositiveIntegerField("XP", null=True, blank=True)
    description = models.TextField(blank=True)
    physical_description = models.TextField(
        "Physical description",
        max_length=4000,
        blank=True,
        default="",
        db_default="",
        help_text=(
            "What do people see when they meet your character? "
            "Describe their build, hair, clothes, scars or how they move. A line or a page is fine."
        ),
    )
    personality_traits = models.TextField(
        "Personality traits",
        max_length=2000,
        blank=True,
        default="",
        db_default="",
        help_text="How does your character act? A habit, a mood, a way of talking.",
    )
    ideals = models.TextField(
        "Ideals",
        max_length=2000,
        blank=True,
        default="",
        db_default="",
        help_text="What do they believe in?",
    )
    bonds = models.TextField(
        "Bonds",
        max_length=2000,
        blank=True,
        default="",
        db_default="",
        help_text="Who or what do they care about most?",
    )
    flaws = models.TextField(
        "Flaws",
        max_length=2000,
        blank=True,
        default="",
        db_default="",
        help_text="What gets them into trouble?",
    )
    # NULL means "not given". The columns allow NULL, so they need no db_default.
    height_in = models.PositiveSmallIntegerField(
        "Height",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(360)],
        help_text="Height in inches.",
    )
    weight_lb = models.PositiveSmallIntegerField(
        "Weight",
        null=True,
        blank=True,
        validators=[
            MinValueValidator(1, message="Enter a weight from 1 to 5,000 lb."),
            MaxValueValidator(5000, message="Enter a weight from 1 to 5,000 lb."),
        ],
        help_text="Weight in pounds.",
    )
    shop_open = models.BooleanField(default=False)
    starting_equipment_claimed = models.BooleanField(default=False)
    setup_open = models.BooleanField(
        default=False, db_default=False, help_text="The character setup guide is open."
    )
    starting_items_marked_done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="User who marked starting items as done (admin override).",
    )
    starting_items_marked_done_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When starting items were marked as done (admin override).",
    )
    created = models.DateTimeField(auto_now_add=True)
    last_printed_at = models.DateTimeField(null=True, blank=True)
    # Death and archive
    died_on = models.DateField(null=True, blank=True)
    death_note = models.TextField(blank=True)
    appearance_bonus_given = models.BooleanField(default=False, db_default=False)
    personality_bonus_given = models.BooleanField(default=False, db_default=False)
    archived_at = models.DateTimeField(null=True, blank=True)

    objects = CharacterManager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.rules_edition and self.club_id:
            self.rules_edition = club_edition(self.club)
        super().save(*args, **kwargs)

    def clean(self):
        if self.owner_id and self.owner.club_id != self.club_id:
            raise ValidationError("Owner must be a member of the character's club.")

    def personality_entries(self):
        """Return (field name, label, text) for each filled personality field."""
        entries = []
        for name in PERSONALITY_FIELDS:
            text = getattr(self, name)
            if text.strip():
                entries.append((name, self._meta.get_field(name).verbose_name, text))
        return entries

    def has_about_text(self):
        """Tell whether the About step has any text."""
        return bool(
            self.description.strip()
            or self.physical_description.strip()
            or self.personality_entries()
        )

    @property
    def class_summary(self):
        """Display text for all classes, e.g. ``Fighter 3 (Champion) / Wizard 2``.

        Each class shows its subclass in brackets. Level history uses the plain
        ``classes.class_summary`` instead.
        """
        from . import classes

        return classes.class_summary_with_subclass(self)

    @property
    def is_dead(self):
        return self.died_on is not None

    @property
    def is_archived(self):
        return self.archived_at is not None

    @property
    def is_active(self):
        return self.archived_at is None


class SelectedCharacter(models.Model):
    """The character a member is acting as in a club (one row per membership)."""

    club_path = "membership__club"

    membership = models.OneToOneField(
        "accounts.Membership", on_delete=models.CASCADE, related_name="selected_character"
    )
    character = models.ForeignKey(
        Character, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.membership} acts as {self.character}"


class JunkMark(models.Model):
    """Items a character set aside to sell. Capped on read; never touches the ledger."""

    club_path = "character__club"

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="junk_marks")
    item = models.ForeignKey("items.Item", on_delete=models.CASCADE, related_name="junk_marks")
    quantity = models.PositiveIntegerField()

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["character", "item"], name="unique_junk_per_item"),
            models.CheckConstraint(condition=models.Q(quantity__gte=1), name="junk_quantity_min"),
        ]

    def __str__(self):
        return f"{self.character}: {self.quantity} × {self.item} junk"


class ItemNote(models.Model):
    """A player's private note on one item in their character's inventory.

    One row per character and item, never per unit in a stack. The row is kept
    when the item leaves the inventory, so the note hides and returns with the
    item. Never touches the ledger or the item catalogue.
    """

    club_path = "character__club"

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="item_notes")
    item = models.ForeignKey("items.Item", on_delete=models.CASCADE, related_name="+")
    text = models.TextField(max_length=1000)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["character", "item"], name="unique_item_note_per_item"),
            models.CheckConstraint(condition=~models.Q(text=""), name="item_note_text_non_empty"),
        ]

    def __str__(self):
        return f"{self.character}: note on {self.item}"


class FavoriteItem(models.Model):
    """A player's favorite item in their character's inventory.

    One row per character and item. The row is kept when the item leaves the
    inventory, so the favorite hides and returns with the item. Never touches
    the ledger or the item catalogue.
    """

    club_path = "character__club"

    character = models.ForeignKey(
        Character, on_delete=models.CASCADE, related_name="favorite_items"
    )
    item = models.ForeignKey("items.Item", on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "item"], name="unique_favorite_item_per_character"
            )
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.character}: favorite {self.item}"


class CharacterStatusChange(AppendOnlyModel):
    """Append-only history of a character's death/archive state changes."""

    club_path = "character__club"

    class Kind(models.TextChoices):
        DIED = "died", "Died"
        REVIVED = "revived", "Revived"
        ARCHIVED = "archived", "Archived"
        UNARCHIVED = "unarchived", "Unarchived"

    character = models.ForeignKey(
        Character, on_delete=models.PROTECT, related_name="status_changes"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)
    note = models.TextField(blank=True)
    date = models.DateField(default=timezone.localdate)

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["-at", "-id"]
        indexes = [
            models.Index(fields=["character", "at"]),
        ]

    def __str__(self):
        return f"{self.character} {self.kind} at {self.at}"


class CharacterAddedClass(models.Model):
    """A class a character added after its first class (multiclassing).

    The first class stays on ``Character.class_option``/``char_class``. Its
    level is ``Character.level`` minus the sum of these rows. Written only by
    ``player_characters.classes``.
    """

    club_path = "character__club"

    character = models.ForeignKey(Character, on_delete=models.CASCADE, related_name="added_classes")
    character_class = models.ForeignKey(
        "character_options.CharacterClass",
        on_delete=models.PROTECT,
        related_name="added_to_characters",
    )
    levels = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(20)]
    )
    position = models.PositiveSmallIntegerField(default=0)
    added_at = models.DateTimeField(default=timezone.now)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["character", "character_class"], name="pc_added_class_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(levels__gte=1), name="pc_added_class_levels_gte_1"
            ),
        ]

    def __str__(self):
        return f"{self.character}: {self.character_class} {self.levels}"


class CharacterLevelChange(AppendOnlyModel):
    """Append-only history of a character's level and class changes."""

    club_path = "character__club"

    class Kind(models.TextChoices):
        LEVEL_UP = "level_up", "Level up"
        CORRECTED = "corrected", "Corrected"
        EDITED = "edited", "Edited"

    character = models.ForeignKey(Character, on_delete=models.PROTECT, related_name="level_changes")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    character_class = models.ForeignKey(
        "character_options.CharacterClass",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    class_name = models.CharField(max_length=60, blank=True)
    total_before = models.PositiveSmallIntegerField(null=True, blank=True)
    total_after = models.PositiveSmallIntegerField(null=True, blank=True)
    classes_before = models.CharField(max_length=200, blank=True)
    classes_after = models.CharField(max_length=200, blank=True)
    by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=200, blank=True)

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["-at", "-id"]
        indexes = [
            models.Index(fields=["character", "at"], name="pc_levelchange_char_at"),
        ]

    def __str__(self):
        return f"{self.character} {self.kind} at {self.at}"
