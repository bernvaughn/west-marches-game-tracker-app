from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q, Value
from django.db.models.functions import Lower, Replace

from accounts.scoping import ClubScopedManager
from ledger.models import AppendOnlyManager, AppendOnlyModel, LedgerEntry

from . import armor, weapons
from .leaves_behind import validate_leaves_behind_qty, validate_leaves_behind_target
from .magic_types import MagicType
from .rarity import GROUPS, MAGIC
from .traits import PALETTE, default_color


class Item(models.Model):
    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="items")
    name = models.CharField(max_length=200)
    symbol = models.CharField(max_length=8, blank=True)
    description = models.TextField(blank=True)
    details = models.TextField(blank=True)
    gm_details = models.TextField(
        blank=True,
        verbose_name="GM-only details",
        help_text=(
            "Only game masters and club admins see this. Use it for secrets, such as a curse."
        ),
    )
    rarity = models.CharField(max_length=16, choices=GROUPS, blank=True)
    magic_type = models.CharField(max_length=16, choices=MagicType.choices, blank=True)
    value_cp = models.PositiveIntegerField(default=0)
    retired = models.BooleanField(default=False)
    is_container = models.BooleanField(default=False)
    is_stacked = models.BooleanField(default=False)
    no_starting_equipment = models.BooleanField(
        default=False,
        verbose_name="Not allowed as starting equipment",
    )
    is_srd = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Seeded from the SRD. Set by the seeders, not by the item form.",
    )
    srd_edited = models.BooleanField(
        default=False,
        db_default=False,
        help_text="An SRD item whose seeded fields a person or agent changed. Never cleared.",
    )
    unit_name = models.CharField(max_length=40, blank=True)
    value_units = models.PositiveIntegerField(default=1)
    weight_hundredth_lb = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "Weight of `weight_units` units in hundredths of a pound. Leave blank if unknown."
        ),
    )
    weight_units = models.PositiveIntegerField(
        default=1,
        help_text="How many units the weight covers. 1 for a normal item.",
    )
    armor_base_ac = models.PositiveSmallIntegerField(
        "Base AC",
        null=True,
        blank=True,
        help_text="AC of armor worn alone. Leave blank for an item that is not armor.",
    )
    armor_dex = models.CharField(
        "Dexterity rule",
        max_length=8,
        blank=True,
        default="",
        db_default="",
        choices=armor.DEX_RULES,
        help_text="How much Dexterity the armor allows. Set exactly when base AC is set.",
    )
    ac_bonus = models.SmallIntegerField(
        "AC bonus",
        null=True,
        blank=True,
        help_text="AC a shield, ring or magic armor adds, from -10 to +10, not 0.",
    )
    weapon_category = models.CharField(
        max_length=16, choices=weapons.WEAPON_CATEGORIES, blank=True, default="", db_default=""
    )
    damage_dice = models.CharField(max_length=12, blank=True, default="", db_default="")
    damage_type = models.CharField(
        max_length=16, choices=weapons.DAMAGE_TYPES, blank=True, default="", db_default=""
    )
    versatile_dice = models.CharField(max_length=12, blank=True, default="", db_default="")
    weapon_properties = models.CharField(max_length=200, blank=True, default="", db_default="")
    range_normal_ft = models.PositiveSmallIntegerField(null=True, blank=True)
    range_long_ft = models.PositiveSmallIntegerField(null=True, blank=True)
    mastery = models.CharField(
        max_length=8, choices=weapons.MASTERIES, blank=True, default="", db_default=""
    )
    coins_min_cp = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Smallest coin amount in copper.",
    )
    coins_max_cp = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Largest coin amount in copper.",
    )
    coins_round_cp = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Round-to step in copper.",
    )
    tags = models.ManyToManyField(
        "ItemTag",
        blank=True,
        related_name="items",
    )
    base_item = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="generated_items",
        help_text="Set when this item was generated from a base item plus an enchantment.",
    )
    enchantment = models.ForeignKey(
        "Enchantment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="generated_items",
        help_text="Set when this item was generated from a base item plus an enchantment.",
    )
    enchantment_choice = models.CharField(
        max_length=200,
        blank=True,
        help_text="Chosen option of the enchantment, such as Fire. Blank when it has no choices.",
    )
    leaves_behind = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="left_behind_by",
        help_text="Item left behind when this item is consumed, for example an empty vial.",
    )
    leaves_behind_qty = models.PositiveIntegerField(
        default=1,
        help_text="How many of the leaves-behind item each consumed unit leaves (1-99).",
    )
    sync_warning = models.TextField(
        blank=True,
        help_text=(
            "Warning from the last generated-item sync, such as a name clash. "
            "Cleared on a clean sync."
        ),
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(range_normal_ft__isnull=True, range_long_ft__isnull=True)
                | Q(
                    range_normal_ft__isnull=False,
                    range_long_ft__isnull=False,
                    range_long_ft__gte=F("range_normal_ft"),
                ),
                name="item_weapon_range_pair",
            ),
            models.CheckConstraint(
                condition=~Q(weapon_category="")
                | Q(
                    damage_dice="",
                    damage_type="",
                    versatile_dice="",
                    weapon_properties="",
                    range_normal_ft__isnull=True,
                    range_long_ft__isnull=True,
                    mastery="",
                ),
                name="item_weapon_needs_category",
            ),
            models.CheckConstraint(
                condition=Q(armor_base_ac__isnull=True)
                | Q(armor_base_ac__gte=armor.BASE_MIN, armor_base_ac__lte=armor.BASE_MAX),
                name="item_armor_base_ac_1_30",
            ),
            models.CheckConstraint(
                condition=Q(armor_dex__in=["", *sorted(armor.DEX_KEYS)]),
                name="item_armor_dex_valid",
            ),
            models.CheckConstraint(
                condition=Q(armor_base_ac__isnull=True, armor_dex="")
                | Q(armor_base_ac__isnull=False, armor_dex__gt=""),
                name="item_armor_dex_with_base",
            ),
            models.CheckConstraint(
                condition=Q(ac_bonus__isnull=True)
                | (
                    Q(ac_bonus__gte=armor.BONUS_MIN, ac_bonus__lte=armor.BONUS_MAX) & ~Q(ac_bonus=0)
                ),
                name="item_ac_bonus_range",
            ),
            models.CheckConstraint(
                condition=~Q(is_stacked=True, is_container=True),
                name="item_not_stacked_and_container",
            ),
            models.CheckConstraint(
                condition=Q(value_units__gte=1),
                name="item_value_units_ge_1",
            ),
            models.CheckConstraint(
                condition=Q(weight_units__gte=1),
                name="item_weight_units_ge_1",
            ),
            models.CheckConstraint(
                condition=Q(is_stacked=False) | ~Q(unit_name=""),
                name="item_stacked_needs_unit_name",
            ),
            models.CheckConstraint(
                condition=Q(coins_min_cp__isnull=True, coins_max_cp__isnull=True)
                | Q(coins_min_cp__isnull=False, coins_max_cp__isnull=False),
                name="item_coins_both_or_neither",
            ),
            models.CheckConstraint(
                condition=Q(coins_min_cp__isnull=True) | Q(coins_max_cp__gte=F("coins_min_cp")),
                name="item_coins_max_ge_min",
            ),
            models.CheckConstraint(
                condition=Q(coins_max_cp__isnull=True) | Q(coins_max_cp__gte=1),
                name="item_coins_max_ge_1",
            ),
            models.CheckConstraint(
                condition=Q(coins_round_cp__isnull=True) | Q(coins_round_cp__gte=1),
                name="item_coins_round_ge_1",
            ),
            models.CheckConstraint(
                condition=Q(coins_round_cp__isnull=True) | Q(coins_max_cp__isnull=False),
                name="item_coins_round_needs_range",
            ),
            models.CheckConstraint(
                condition=Q(base_item__isnull=True, enchantment__isnull=True)
                | Q(base_item__isnull=False, enchantment__isnull=False),
                name="item_base_and_enchantment_together",
            ),
            models.UniqueConstraint(
                fields=["base_item", "enchantment", "enchantment_choice"],
                condition=Q(base_item__isnull=False),
                name="item_generated_unique",
            ),
            models.CheckConstraint(
                condition=Q(leaves_behind_qty__gte=1, leaves_behind_qty__lte=99),
                name="item_leaves_behind_qty_1_99",
            ),
            models.CheckConstraint(
                condition=Q(leaves_behind__isnull=True) | ~Q(leaves_behind=F("id")),
                name="item_not_leave_itself",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        problems = armor.armor_errors(self.armor_base_ac, self.armor_dex, self.ac_bonus)
        problems.update(
            weapons.weapon_errors(
                weapon_category=self.weapon_category,
                damage_dice=self.damage_dice,
                damage_type=self.damage_type,
                versatile_dice=self.versatile_dice,
                weapon_properties=self.weapon_properties,
                range_normal_ft=self.range_normal_ft,
                range_long_ft=self.range_long_ft,
                mastery=self.mastery,
            )
        )
        if problems:
            raise ValidationError(problems)
        if self.leaves_behind_id is not None and self.club_id is not None:
            try:
                validate_leaves_behind_target(self, self.leaves_behind)
            except ValidationError as exc:
                raise ValidationError({"leaves_behind": exc.messages}) from exc
        try:
            validate_leaves_behind_qty(self.leaves_behind_qty)
        except ValidationError as exc:
            raise ValidationError({"leaves_behind_qty": exc.messages}) from exc

    @property
    def is_coin_bag(self):
        """True when this container has a coin range."""

        return self.is_container and self.coins_max_cp is not None

    @property
    def sorted_tags(self):
        """Tags sorted by name, ignoring case.

        Uses the prefetch cache when the queryset was prefetched with
        ``prefetch_related("tags")``. Returns ``[]`` for an unsaved item
        (no pk), whose many-to-many relation cannot be used yet.
        """

        if self.pk is None:
            return []
        return sorted(self.tags.all(), key=lambda tag: tag.name.lower())


class ContainerSlot(models.Model):
    club_path = "container__club"

    container = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="slots")
    chance_pct = models.PositiveSmallIntegerField(default=100)
    unknown = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(chance_pct__gte=1, chance_pct__lte=100),
                name="container_slot_chance_pct_1_100",
            ),
        ]

    def __str__(self):
        return f"Slot {self.position} on {self.container.name}"


class ContainerSlotOption(models.Model):
    club_path = "slot__container__club"

    slot = models.ForeignKey(ContainerSlot, on_delete=models.CASCADE, related_name="options")
    item = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="container_option_uses")
    qty_min = models.PositiveIntegerField(default=1)
    qty_max = models.PositiveIntegerField(default=1)
    weight = models.PositiveIntegerField(default=1)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(qty_min__gte=1),
                name="container_slot_option_qty_min_ge_1",
            ),
            models.CheckConstraint(
                condition=Q(qty_max__gte=models.F("qty_min")),
                name="container_slot_option_qty_max_gte_qty_min",
            ),
            models.CheckConstraint(
                condition=Q(weight__gte=1),
                name="container_slot_option_weight_ge_1",
            ),
        ]

    def __str__(self):
        return f"{self.item.name} x{self.qty_min}-{self.qty_max} on slot {self.slot_id}"


class RecentItemPick(models.Model):
    club_path = "membership__club"

    membership = models.ForeignKey(
        "accounts.Membership",
        on_delete=models.CASCADE,
        related_name="recent_item_picks",
    )
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="recent_picks")
    used_at = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-used_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "item"],
                name="recent_item_pick_unique_membership_item",
            ),
        ]

    def __str__(self):
        return f"{self.membership} picked {self.item}"


class ClubWeightSettings(models.Model):
    """Club-level settings for weight tracking."""

    club_path = "club"

    club = models.OneToOneField(
        "accounts.Club", on_delete=models.CASCADE, related_name="weight_settings"
    )
    count_coin_weight = models.BooleanField(
        "Count coin weight",
        default=False,
        help_text="Count coins toward carrying weight at 50 coins per pound.",
    )

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "Club weight settings"

    def __str__(self):
        return f"Weight settings for {self.club}"


def normalize_tag_name(name):
    """Fold case, underscores and runs of spaces so ``giant_slayer`` equals ``giant slayer``."""
    return " ".join(name.replace("_", " ").split()).lower()


def tag_named(queryset, name):
    """Filter an ItemTag queryset to the tag that matches ``name`` with underscores or spaces."""
    return queryset.annotate(_norm_name=Lower(Replace("name", Value("_"), Value(" ")))).filter(
        _norm_name=normalize_tag_name(name)
    )


class ItemTag(models.Model):
    """A tag for items, scoped to a club."""

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club",
        on_delete=models.CASCADE,
        related_name="item_tags",
    )
    name = models.CharField(max_length=40)
    color = models.CharField(max_length=10, blank=True, default="", choices=PALETTE)
    retired = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = [Lower("name")]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "club",
                name="item_tag_unique_club_name_ci",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = normalize_tag_name(self.name)
        super().save(*args, **kwargs)

    def clean(self):
        """Store the name with underscores as single spaces (and collapsed runs of spaces)."""
        self.name = normalize_tag_name(self.name)

    @property
    def pill_color(self):
        """The chosen palette key, or the stable default for the name (U361)."""

        return self.color or default_color(self.name)


class Enchantment(models.Model):
    """A club-level enchantment definition (U207-U211).

    A generated item is an ``Item`` whose ``base_item`` and ``enchantment``
    point at a base item and one of these rows. ``items/enchanting.py`` is the
    single entry point that makes such items.
    """

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club",
        on_delete=models.CASCADE,
        related_name="enchantments",
    )
    name_pattern = models.CharField(
        max_length=200,
        help_text="Name of the generated item. Must contain {base} exactly once.",
    )
    flat_cp = models.PositiveIntegerField(
        default=0,
        help_text="Flat price added per unit of the base item (U209).",
    )
    rarity = models.CharField(
        max_length=16,
        choices=[(r.value, r.label) for r in MAGIC],
        blank=True,
        help_text="Magic rarity of the generated item. Blank means no rarity.",
    )
    description = models.TextField(blank=True)
    gm_details = models.TextField(
        blank=True,
        verbose_name="GM-only details",
        help_text="Only game masters and club admins see this.",
    )
    no_starting_equipment = models.BooleanField(
        default=False,
        verbose_name="Not allowed as starting equipment",
    )
    cannot_be_removed = models.BooleanField(
        default=False,
        help_text="Read from the enchantment; generated items carry no own column for it.",
    )
    choice_label = models.CharField(
        max_length=100,
        blank=True,
        help_text="Label for the choice, such as 'Resistance type'. Required when choices exist.",
    )
    choices = models.JSONField(
        default=list,
        blank=True,
        help_text="List of choice strings, such as ['Fire', 'Cold']. Empty means no choice.",
    )
    retired = models.BooleanField(
        default=False,
        help_text="A retired enchantment cannot be used for new generated items (U213).",
    )
    tags_added = models.ManyToManyField(ItemTag, blank=True, related_name="enchantments_adding")
    tags_removed = models.ManyToManyField(ItemTag, blank=True, related_name="enchantments_removing")
    require_all = models.ManyToManyField(
        ItemTag, blank=True, related_name="enchantments_requiring_all"
    )
    require_any = models.ManyToManyField(
        ItemTag, blank=True, related_name="enchantments_requiring_any"
    )
    require_none = models.ManyToManyField(
        ItemTag, blank=True, related_name="enchantments_excluding"
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = [Lower("name_pattern")]
        constraints = [
            models.UniqueConstraint(
                Lower("name_pattern"),
                "club",
                name="enchantment_unique_club_pattern_ci",
            ),
        ]

    def __str__(self):
        return self.name_pattern

    def save(self, *args, **kwargs):
        self.name_pattern = self.name_pattern.strip()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        pattern = self.name_pattern or ""
        if pattern.count("{base}") != 1:
            raise ValidationError({"name_pattern": "The pattern must contain {base} exactly once."})
        choices = self.choices or []
        if not isinstance(choices, list) or any(
            not isinstance(c, str) or not c.strip() for c in choices
        ):
            raise ValidationError({"choices": "Choices must be a list of non-blank strings."})
        if len({c.strip().lower() for c in choices}) != len(choices):
            raise ValidationError({"choices": "Choices must be unique, ignoring case."})
        if choices and not (self.choice_label or "").strip():
            raise ValidationError(
                {"choice_label": "A choice label is required when choices are set."}
            )
        # The tag sets are M2M, so same-club membership is checked in the form layer.


class ContainerOpening(AppendOnlyModel):
    club_path = "character__club"

    objects = AppendOnlyManager()

    entry = models.OneToOneField(LedgerEntry, on_delete=models.PROTECT, related_name="opening")
    container = models.ForeignKey(Item, on_delete=models.PROTECT, related_name="openings")
    character = models.ForeignKey("player_characters.Character", on_delete=models.PROTECT)
    result = models.JSONField(default=list)
    coins_cp = models.PositiveIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Opening of {self.container} for {self.character}"
