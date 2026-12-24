"""Club goals: what a club builds together, the gifts toward it and what it opens."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Now
from django.utils import timezone

from accounts.scoping import ClubScopedManager
from ledger.models import AppendOnlyManager, AppendOnlyModel
from shops.buildings import Building
from shops.street_positions import first_free_street_position


class ClubGoal(models.Model):
    club_path = "club"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        FINISHED = "finished", "Finished"
        CLOSED = "closed", "Closed"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="goals")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="", db_default="")
    building = models.CharField(
        max_length=24,
        choices=Building.choices,
        default=Building.GUILD_HALL,
        db_default=Building.GUILD_HALL,
    )
    street_position = models.PositiveSmallIntegerField(default=0, db_default=0)
    coins_needed = models.PositiveIntegerField(default=0, db_default=0)
    points_needed = models.PositiveIntegerField(default=0, db_default=0)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.OPEN, db_default=Status.OPEN
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created = models.DateTimeField(default=timezone.now, db_default=Now())
    finished_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    is_starter = models.BooleanField(default=False, db_default=False)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["street_position", "id"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if self._state.adding and not self.street_position:
            self.street_position = first_free_street_position(self.club)
        super().save(*args, **kwargs)


class GoalItemNeed(models.Model):
    club_path = "goal__club"

    goal = models.ForeignKey(ClubGoal, on_delete=models.CASCADE, related_name="item_needs")
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveIntegerField(default=1, db_default=1)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["goal", "item"], name="goals_item_need_once"),
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="goals_item_need_quantity_positive"
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.item} for {self.goal}"

    def clean(self):
        if self.item_id and self.goal_id and self.item.club_id != self.goal.club_id:
            raise ValidationError({"item": "This item belongs to another club."})


class GoalGift(AppendOnlyModel):
    club_path = "goal__club"

    goal = models.ForeignKey(ClubGoal, on_delete=models.PROTECT, related_name="gifts")
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="goal_gifts"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    coins = models.PositiveIntegerField(default=0, db_default=0)
    points = models.PositiveIntegerField(default=0, db_default=0)
    ledger_entry = models.OneToOneField(
        "ledger.LedgerEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="goal_gift",
    )
    point_entry = models.OneToOneField(
        "downtime.DowntimePointEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="goal_gift",
    )
    created = models.DateTimeField(default=timezone.now, db_default=Now())

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["created", "id"]

    def __str__(self):
        return f"Gift from {self.character} to {self.goal}"


class GoalGiftItem(AppendOnlyModel):
    club_path = "gift__goal__club"

    gift = models.ForeignKey(GoalGift, on_delete=models.PROTECT, related_name="items")
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveIntegerField(default=1, db_default=1)

    objects = AppendOnlyManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="goals_gift_item_quantity_positive"
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.item}"


_TARGETS = ("shop", "quest", "downtime_action", "location")


def _only(kind, target):
    q = Q(kind=kind)
    for name in _TARGETS:
        q &= Q(**{f"{name}__isnull": name != target})
    return q


class GoalReward(models.Model):
    club_path = "goal__club"

    class Kind(models.TextChoices):
        SHOP = "shop", "Shop"
        QUEST = "quest", "Quest"
        DOWNTIME = "downtime", "Downtime action"
        LOCATION = "location", "Map location"

    goal = models.ForeignKey(ClubGoal, on_delete=models.CASCADE, related_name="rewards")
    kind = models.CharField(
        max_length=10, choices=Kind.choices, default=Kind.SHOP, db_default=Kind.SHOP
    )
    shop = models.ForeignKey(
        "shops.Shop", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    quest = models.ForeignKey(
        "quests.Quest", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    downtime_action = models.ForeignKey(
        "downtime.DowntimeAction", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    location = models.ForeignKey(
        "map.Location", null=True, blank=True, on_delete=models.CASCADE, related_name="+"
    )
    opened_at = models.DateTimeField(null=True, default=timezone.now, db_default=Now())
    planned_at = models.DateTimeField(null=True, blank=True)
    planned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    opened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    _only("shop", "shop")
                    | _only("quest", "quest")
                    | _only("downtime", "downtime_action")
                    | _only("location", "location")
                ),
                name="goals_reward_one_target",
            ),
            *[
                models.UniqueConstraint(
                    fields=["goal", name],
                    condition=Q(**{f"{name}__isnull": False}),
                    name=f"goals_reward_{name}_once",
                )
                for name in _TARGETS
            ],
            *[
                models.UniqueConstraint(
                    fields=[name],
                    condition=Q(opened_at__isnull=True, **{f"{name}__isnull": False}),
                    name=f"goals_reward_{name}_planned_once",
                )
                for name in _TARGETS
            ],
        ]

    def __str__(self):
        return f"{self.get_kind_display()} reward for {self.goal}"
