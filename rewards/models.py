from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Now
from django.utils import timezone

from accounts.scoping import ClubScopedManager
from ledger.models import AppendOnlyManager, AppendOnlyModel


class RewardRequest(models.Model):
    """A player's ask for the rewards a character earned in one session."""

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="reward_requests"
    )
    message = models.OneToOneField(
        "accounts.Message", on_delete=models.CASCADE, related_name="reward_request"
    )
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="reward_requests"
    )
    # Null means the items were earned before the character joined the app.
    session = models.ForeignKey(
        "play_sessions.PlaySession",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reward_requests",
    )
    ask_loot = models.BooleanField(default=False, db_default=False)
    ask_xp = models.BooleanField(default=False, db_default=False)
    ask_points = models.BooleanField(default=False, db_default=False)
    coins = models.PositiveIntegerField(default=0, db_default=0, help_text="Copper pieces.")
    # Null means "whatever the GM gave the table".
    xp = models.PositiveIntegerField(null=True, blank=True)
    points = models.PositiveIntegerField(null=True, blank=True)
    source = models.CharField(max_length=200, blank=True, default="", db_default="")
    decline_note = models.TextField(blank=True, default="", db_default="")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    wrapup = models.ForeignKey(
        "play_sessions.SessionWrapup",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True, db_default=Now())

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created", "-id"]
        indexes = [
            models.Index(fields=["character", "session"], name="rewards_req_char_session_idx"),
        ]

    def __str__(self):
        return f"Reward request {self.pk} for {self.character}"


class RewardRequestLine(models.Model):
    """One item (or free-text item) in a reward request."""

    club_path = "request__club"

    request = models.ForeignKey(RewardRequest, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(
        "items.Item", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    text = models.CharField(max_length=200, blank=True, default="", db_default="")
    quantity = models.PositiveSmallIntegerField(default=1, db_default=1)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(item__isnull=False, text="") | (Q(item__isnull=True) & ~Q(text="")),
                name="rewards_line_item_xor_text",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="rewards_line_quantity_gte_1"
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.item or self.text}"


class RewardGrant(models.Model):
    """What a GM gave for a request. At most one active grant per request."""

    club_path = "request__club"

    request = models.ForeignKey(RewardRequest, on_delete=models.PROTECT, related_name="grants")
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="+"
    )
    session = models.ForeignKey(
        "play_sessions.PlaySession",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    xp = models.PositiveIntegerField(default=0, db_default=0)
    note = models.TextField(blank=True, default="", db_default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    created = models.DateTimeField(auto_now_add=True, db_default=Now())
    notice = models.ForeignKey(
        "player_items.PlayerNotice",
        null=True,
        editable=False,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    ledger_entries = models.ManyToManyField("ledger.LedgerEntry", blank=True, related_name="+")
    point_entries = models.ManyToManyField(
        "downtime.DowntimePointEntry", blank=True, related_name="+"
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["request"],
                condition=Q(undone_at__isnull=True),
                name="rewards_one_active_grant_per_request",
            ),
        ]

    def __str__(self):
        return f"Grant {self.pk} for request {self.request_id}"

    @property
    def is_active(self):
        return self.undone_at is None


class RewardMark(models.Model):
    """A player's note that one reward needs no recording for one session."""

    club_path = "character__club"

    class Reward(models.TextChoices):
        LOOT = "loot", "Loot"
        XP = "xp", "XP"
        POINTS = "points", "Downtime points"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.CASCADE, related_name="reward_marks"
    )
    session = models.ForeignKey(
        "play_sessions.PlaySession", on_delete=models.CASCADE, related_name="+"
    )
    reward = models.CharField(max_length=10, choices=Reward, default=Reward.LOOT, db_default="loot")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created = models.DateTimeField(auto_now_add=True, db_default=Now())

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "session", "reward"], name="rewards_mark_unique"
            ),
        ]

    def __str__(self):
        return f"{self.character}: no {self.reward} for {self.session_id}"


class OutsideRewardsDismissal(models.Model):
    """A character's owner hid the "items earned before the app" prompt."""

    club_path = "character__club"

    character = models.OneToOneField(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="outside_rewards_dismissal",
    )
    dismissed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    dismissed_at = models.DateTimeField(default=timezone.now, db_default=Now())

    objects = ClubScopedManager()

    def __str__(self):
        return f"Outside rewards prompt hidden for {self.character}"


class SelfXP(AppendOnlyModel):
    """A signed XP change made by a player. Append-only."""

    class Kind(models.TextChoices):
        ADDED = "added"
        CORRECTED = "corrected"

    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="self_xp"
    )
    session = models.ForeignKey(
        "play_sessions.PlaySession",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    kind = models.CharField(
        max_length=10, choices=Kind.choices, default=Kind.ADDED, db_default=Kind.ADDED
    )
    amount = models.IntegerField()
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    note = models.TextField(blank=True, default="", db_default="")
    created = models.DateTimeField(auto_now_add=True, db_default=Now())

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["-created", "-id"]

    def __str__(self):
        return f"{self.character} {self.get_kind_display().lower()} XP ({self.amount:+d})"
