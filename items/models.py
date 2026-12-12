from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from accounts.scoping import ClubScopedManager
from ledger.models import AppendOnlyManager, AppendOnlyModel, LedgerEntry

from .magic_types import MagicType
from .rarity import GROUPS


class Item(models.Model):
    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="items")
    name = models.CharField(max_length=200)
    symbol = models.CharField(max_length=8, blank=True)
    description = models.TextField(blank=True)
    traits = models.TextField(blank=True)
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

    objects = ClubScopedManager()

    class Meta:
        ordering = ["name"]
        constraints = [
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
        ]

    def __str__(self):
        return self.name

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
    unknown = models.BooleanField(default=False)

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


class ItemTag(models.Model):
    """A tag for items, scoped to a club."""

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club",
        on_delete=models.CASCADE,
        related_name="item_tags",
    )
    name = models.CharField(max_length=40)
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
        self.name = self.name.strip()
        super().save(*args, **kwargs)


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
