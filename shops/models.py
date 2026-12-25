from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from accounts.scoping import ClubScopedManager
from shops.buildings import Building

MAX_DEPARTMENTS = 12


class Shop(models.Model):
    class Color(models.TextChoices):
        PARCHMENT = "parchment", "Parchment"
        FOREST = "forest", "Forest"
        EMBER = "ember", "Ember"
        OCEAN = "ocean", "Ocean"
        VIOLET = "violet", "Violet"
        SLATE = "slate", "Slate"

    class Silhouette(models.TextChoices):
        HOODED_TRADER = "hooded_trader", "Hooded trader"
        DWARF_SMITH = "dwarf_smith", "Dwarf smith"
        ROBED_MAGE = "robed_mage", "Robed mage"
        HALFLING_GROCER = "halfling_grocer", "Halfling grocer"
        ELF_FLETCHER = "elf_fletcher", "Elf fletcher"
        BURLY_INNKEEPER = "burly_innkeeper", "Burly innkeeper"
        OLD_ALCHEMIST = "old_alchemist", "Old alchemist"
        GOBLIN_PEDDLER = "goblin_peddler", "Goblin peddler"
        WANDERING_BARD = "wandering_bard", "Wandering bard"
        VEILED_MERCHANT = "veiled_merchant", "Veiled merchant"
        ORC_TANNER = "orc_tanner", "Orc tanner"
        GNOME_TINKERER = "gnome_tinkerer", "Gnome tinkerer"
        TIEFLING_SCRIBE = "tiefling_scribe", "Tiefling scribe"
        DRAGONBORN_ARMORER = "dragonborn_armorer", "Dragonborn armorer"
        HEDGE_WITCH = "hedge_witch", "Hedge witch"
        TEMPLE_PRIEST = "temple_priest", "Temple priest"
        TRAVELING_BARD = "traveling_bard", "Traveling bard"
        RIVER_FISHER = "river_fisher", "River fisher"
        MONOCLED_JEWELER = "monocled_jeweler", "Monocled jeweler"
        RETIRED_ADVENTURER = "retired_adventurer", "Retired adventurer"

    class BuyMode(models.TextChoices):
        EVERYTHING = "everything", "Everything"
        WHITELIST = "whitelist", "Whitelist only"
        STOCKED = "stocked", "Stocked only"

    # Shared catalog alias: shops.buildings.Building (Round 46 Town contract).
    Building = Building

    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="shops")
    is_starter = models.BooleanField(default=False, db_default=False)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    keeper_name = models.CharField(max_length=200, blank=True)
    keeper_description = models.TextField(blank=True)
    lines_first = models.TextField(blank=True, db_default="")
    lines_return = models.TextField(blank=True, db_default="")
    lines_sale = models.TextField(blank=True, db_default="")
    lines_low_stock = models.TextField(blank=True, db_default="")
    sell_percent = models.PositiveIntegerField(default=100)
    buy_percent = models.PositiveIntegerField(default=50)
    buy_mode = models.CharField(max_length=16, choices=BuyMode.choices, default=BuyMode.EVERYTHING)
    color = models.CharField(
        max_length=16, choices=Color.choices, default=Color.PARCHMENT, verbose_name="color"
    )
    silhouette = models.CharField(
        max_length=24, choices=Silhouette.choices, default=Silhouette.HOODED_TRADER
    )
    building = models.CharField(
        max_length=24, choices=Building.choices, default=Building.GENERAL_STORE
    )
    street_position = models.PositiveSmallIntegerField(
        default=0, help_text="Lower numbers stand first on the street."
    )
    symbol = models.CharField(max_length=8, blank=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = [Lower("name"), Lower("keeper_name"), "id"]

    def __str__(self):
        return self.name

    def ordered_departments(self):
        """Return the shop's departments as a list, ordered by position (1 is highest)."""
        return list(self.departments.select_related("tag").order_by("position"))


class TownFixture(models.Model):
    """A fixed place on the street: the cartographer or the graveyard (U247/U248).

    One row per club and kind. It carries its own building and street position
    like any other place, but it cannot be deleted or duplicated.
    """

    class Kind(models.TextChoices):
        CARTOGRAPHER = "cartographer", "Cartographer"
        GRAVEYARD = "graveyard", "Graveyard"

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="town_fixtures"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    building = models.CharField(max_length=24, choices=Building.choices, default=Building.TOWER)
    street_position = models.PositiveSmallIntegerField(
        default=0, help_text="Lower numbers stand first on the street."
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = ["street_position", "kind"]
        constraints = [
            models.UniqueConstraint(
                fields=["club", "kind"],
                name="unique_town_fixture_club_kind",
            ),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} in {self.club}"


class ShopDepartment(models.Model):
    """One department of a shop: a club item tag at a priority position (1 is highest)."""

    club_path = "shop__club"

    shop = models.ForeignKey(
        Shop,
        on_delete=models.CASCADE,
        related_name="departments",
    )
    tag = models.ForeignKey(
        "items.ItemTag",
        on_delete=models.CASCADE,
        related_name="shop_departments",
    )
    position = models.PositiveSmallIntegerField(
        help_text="1 is the highest-ranked department.",
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "tag"],
                name="unique_shop_department_tag",
            ),
            models.UniqueConstraint(
                fields=["shop", "position"],
                name="unique_shop_department_position",
            ),
            models.CheckConstraint(
                condition=Q(position__gte=1),
                name="shop_department_position_ge_1",
            ),
        ]

    def __str__(self):
        return f"{self.tag} in {self.shop} (position {self.position})"


class ShopStock(models.Model):
    club_path = "shop__club"

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="stock")
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="stock_entries")
    bundle_units = models.PositiveIntegerField(default=1)
    quantity = models.PositiveIntegerField(null=True, blank=True)
    sell_percent = models.PositiveIntegerField(null=True, blank=True)
    buy_percent = models.PositiveIntegerField(null=True, blank=True)

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "shop stock"
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "item", "bundle_units"], name="unique_shop_item_bundle"
            ),
            models.CheckConstraint(
                condition=Q(bundle_units__gte=1), name="shop_stock_bundle_units_ge_1"
            ),
        ]

    def __str__(self):
        return f"{self.item} in {self.shop}"


class ShopEnchantment(models.Model):
    """One enchantment a shop offers (U218). Null quantity means unlimited."""

    club_path = "shop__club"

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="enchantment_lines")
    enchantment = models.ForeignKey(
        "items.Enchantment", on_delete=models.CASCADE, related_name="shop_lines"
    )
    quantity = models.PositiveIntegerField(null=True, blank=True)
    sell_percent = models.PositiveIntegerField(null=True, blank=True)
    buy_percent = models.PositiveIntegerField(null=True, blank=True)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["shop", "enchantment"], name="unique_shop_enchantment")
        ]

    def __str__(self):
        return f"{self.enchantment} at {self.shop}"


class ShopBuyEntry(models.Model):
    """An item a shop buys, with an optional buy % override. Kept apart from stock."""

    club_path = "shop__club"

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="buy_entries")
    item = models.ForeignKey("items.Item", on_delete=models.CASCADE, related_name="buy_entries")
    buy_percent = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(1000)],
    )

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "shop buy entries"
        constraints = [
            models.UniqueConstraint(fields=["shop", "item"], name="unique_shop_buy_entry_item"),
        ]

    def __str__(self):
        return f"{self.shop} buys {self.item}"

    def clean(self):
        super().clean()
        if self.shop_id and self.item_id and self.item.club_id != self.shop.club_id:
            raise ValidationError({"item": "This item is not in the shop's club."})


class ShopBuyTagEntry(models.Model):
    """An item tag a shop buys, with an optional buy % override. Covers every item with the tag."""

    club_path = "shop__club"

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="buy_tag_entries")
    tag = models.ForeignKey(
        "items.ItemTag", on_delete=models.CASCADE, related_name="shop_buy_entries"
    )
    buy_percent = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(1000)],
    )

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "shop buy tag entries"
        constraints = [
            models.UniqueConstraint(fields=["shop", "tag"], name="unique_shop_buy_entry_tag"),
        ]

    def __str__(self):
        return f"{self.shop} buys items tagged {self.tag}"

    def clean(self):
        super().clean()
        if self.shop_id and self.tag_id and self.tag.club_id != self.shop.club_id:
            raise ValidationError({"tag": "This tag is not in the shop's club."})


class Rotation(models.Model):
    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="rotations")
    name = models.CharField(max_length=200)
    open_date = models.DateField()
    close_date = models.DateField(null=True, blank=True)
    shops = models.ManyToManyField(Shop, blank=True, related_name="rotations")

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-open_date"]

    def __str__(self):
        return self.name


class FavoriteShop(models.Model):
    """Character's favorite shop or player stall.

    Uses GenericForeignKey to support both Shop (club shops) and Character (player stalls).
    """

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="favorites",
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey("content_type", "object_id")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "content_type", "object_id"],
                name="unique_favorite_per_character_shop",
            )
        ]
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.character} -> {self.content_object}"


class ShopVisit(models.Model):
    """When a character first and last saw a shop.

    Nothing writes rows yet; the greeting slice records full page views.
    """

    club_path = "shop__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="shop_visits"
    )
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="visits")
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(default=timezone.now)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "shop"], name="unique_shop_visit_per_character"
            )
        ]
        ordering = ["-last_seen"]

    def __str__(self):
        return f"{self.character} at {self.shop}"
