from django.conf import settings
from django.db import models
from django.utils import timezone

from accounts.scoping import ClubScopedManager, ClubScopedQuerySet


class AppendOnlyError(Exception):
    """Raised on any attempt to change or delete a ledger row."""


class AppendOnlyQuerySet(ClubScopedQuerySet):
    def update(self, **kwargs):
        raise AppendOnlyError("Ledger rows cannot be updated.")

    def delete(self):
        raise AppendOnlyError("Ledger rows cannot be deleted.")


AppendOnlyManager = models.Manager.from_queryset(AppendOnlyQuerySet)


class AppendOnlyModel(models.Model):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk is not None and not self._state.adding:
            raise AppendOnlyError("Ledger rows cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Ledger rows cannot be deleted.")


class LedgerEntry(AppendOnlyModel):
    club_path = "club"

    class Kind(models.TextChoices):
        AWARD = "award", "Award"
        PURCHASE = "purchase", "Purchase"
        SALE = "sale", "Sale"
        PLAYER_SHOP = "player_shop", "Player stall"
        QUEST_TURN_IN = "quest_turn_in", "Quest turn-in"
        QUEST_REWARD = "quest_reward", "Quest reward"
        CONSUMED = "consumed", "Consumed"
        ADJUSTMENT = "adjustment", "Adjustment"
        REVERSAL = "reversal", "Reversal"
        OPENED = "opened", "Opened"
        ENCHANTED = "enchanted", "Enchanted"
        DISENCHANTED = "disenchanted", "Enchantment removed"
        GOAL_GIFT = "goal_gift", "Club goal gift"
        TRANSFER = "transfer", "Moved between characters"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.PROTECT, related_name="ledger_entries"
    )
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="ledger_entries"
    )
    other_character = models.ForeignKey(
        "player_characters.Character",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="ledger_entries_as_other",
    )
    date = models.DateField(default=timezone.localdate)
    note = models.TextField(blank=True)
    kind = models.CharField(max_length=20, choices=Kind)
    created_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    via_agent = models.BooleanField(default=False)
    shop = models.ForeignKey("shops.Shop", null=True, blank=True, on_delete=models.PROTECT)
    agent_batch = models.ForeignKey(
        "agent_access.ProposedBatch", null=True, blank=True, on_delete=models.PROTECT
    )
    reverses = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversals"
    )
    source_message = models.ForeignKey(
        "accounts.Message",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="granted_entries",
    )
    created = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyManager()

    class Meta:
        verbose_name_plural = "ledger entries"
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.kind} for {self.character} on {self.date}"


class LedgerLine(AppendOnlyModel):
    club_path = "entry__club"

    entry = models.ForeignKey(LedgerEntry, on_delete=models.PROTECT, related_name="lines")
    item = models.ForeignKey("items.Item", null=True, blank=True, on_delete=models.PROTECT)
    quantity = models.IntegerField(default=0)
    coins = models.IntegerField(default=0)

    objects = AppendOnlyManager()

    def __str__(self):
        return f"Line {self.pk} of entry {self.entry_id}"


class LootParcel(models.Model):
    class Kind(models.TextChoices):
        EACH = "each", "Each character gets this"
        SHARED = "shared", "The table shares this"

    kind = models.CharField(
        max_length=10, choices=Kind.choices, default=Kind.EACH, db_default="each"
    )
    one_time = models.BooleanField("One-time", default=False, db_default=False)
    given_out_wrapup = models.ForeignKey(
        "play_sessions.SessionWrapup",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="given_out_parcels",
    )

    location = models.ForeignKey(
        "map.Location",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="loot_parcels",
        verbose_name="Found at",
    )

    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="loot_parcels")
    name = models.CharField(max_length=100)
    coins = models.PositiveIntegerField(default=0, db_default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    updated = models.DateTimeField(auto_now=True)
    objects = ClubScopedManager()

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["club", "name"], name="ledger_lootparcel_club_name_uniq"
            )
        ]

    def __str__(self):
        return self.name

    @property
    def is_shared(self):
        return self.kind == self.Kind.SHARED

    @property
    def is_given_out(self):
        return self.given_out_wrapup_id is not None


class LootParcelLine(models.Model):
    club_path = "parcel__club"

    parcel = models.ForeignKey(LootParcel, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey("items.Item", models.PROTECT, related_name="+")
    quantity = models.PositiveIntegerField(default=1, db_default=1)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["parcel", "item"], name="ledger_lootparcelline_parcel_item_uniq"
            )
        ]
        ordering = ["id"]

    def __str__(self):
        return f"Line {self.pk} of parcel {self.parcel_id}"
