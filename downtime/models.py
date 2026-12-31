from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Now
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone

from accounts.scoping import ClubScopedManager, ClubScopedQuerySet
from downtime.adventure.limits import GATE_MAX, GATE_MIN
from downtime.flavour import builtin_line
from ledger.models import AppendOnlyManager, AppendOnlyModel
from player_characters.models import ABILITIES
from shops.buildings import Building
from shops.street_positions import next_street_position


class DowntimePointEntry(AppendOnlyModel):
    club_path = "character__club"

    class Kind(models.TextChoices):
        AWARD = "award", "Award"
        REMOVE = "remove", "Remove"
        SPEND = "spend", "Spend"
        REQUEST = "request", "Request"
        GIFT = "gift", "Club goal gift"

    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.PROTECT,
        related_name="downtime_point_entries",
    )
    delta = models.IntegerField()
    note = models.TextField(blank=True)
    date = models.DateField(default=timezone.localdate)
    kind = models.CharField(max_length=10, choices=Kind)
    created_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    source = models.CharField(max_length=200, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self):
        return f"{self.character}: {self.delta:+d} ({self.kind})"


class ClearedHeldPoints(models.Model):
    """Snapshot of a hold the club admin chose to discard."""

    club_path = "club"

    class Line(models.TextChoices):
        UPCOMING_RSVP = "upcoming_rsvp", "RSVPs for upcoming sessions"
        PAST_RSVP = "past_rsvp", "RSVPs for past or canceled sessions"
        ATTENDANCE = "attendance", "Attendance at past sessions"
        QUESTS = "quests", "Quest rewards"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE)
    character = models.ForeignKey(
        "player_characters.Character",
        null=True,
        on_delete=models.SET_NULL,
        related_name="cleared_held_points",
    )
    character_name = models.CharField(max_length=200)
    line = models.CharField(max_length=20, choices=Line)
    points = models.IntegerField()
    reason = models.TextField()
    source = models.CharField(max_length=200)
    cleared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    cleared_at = models.DateTimeField(auto_now_add=True, db_default=Now())

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "cleared held points"

    def __str__(self):
        return f"{self.character_name}: {self.points:+d} ({self.reason})"


class DowntimeActionQuerySet(ClubScopedQuerySet):
    def live_on(self, date):
        return self.filter(
            Q(start_date__isnull=True) | Q(start_date__lte=date),
            Q(end_date__isnull=True) | Q(end_date__gte=date),
            held_by_goal=False,
        )

    def with_plain_entries(self):
        return self.filter(entries__isnull=False, entries__outcome__isnull=True).distinct()

    def with_play_flags(self):
        """Annotate `has_root_prompt` and `has_plain_entry` without a join."""
        return self.annotate(
            has_root_prompt=Exists(
                AdventurePrompt.objects.filter(action=OuterRef("pk"), is_root=True)
            ),
            has_plain_entry=Exists(
                DowntimeEntry.objects.filter(action=OuterRef("pk"), outcome__isnull=True)
            ),
        )


class DowntimeAction(models.Model):
    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="downtime_actions"
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    cost = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    per_week_limit = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text="Leave empty for no limit.",
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    building = models.CharField(max_length=24, choices=Building.choices, default=Building.INN)
    street_position = models.PositiveSmallIntegerField(
        default=0, help_text="Lower numbers stand first on the street."
    )
    held_by_goal = models.BooleanField(default=False, db_default=False)
    is_starter = models.BooleanField(default=False, db_default=False)
    created = models.DateTimeField(auto_now_add=True, null=True)

    objects = models.Manager.from_queryset(DowntimeActionQuerySet)()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(condition=Q(cost__gte=1), name="downtime_action_cost_min"),
            models.CheckConstraint(
                condition=Q(per_week_limit__isnull=True) | Q(per_week_limit__gte=1),
                name="downtime_action_per_week_limit_min",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # A new action appends after the club's last place on the street (U243).
        # An explicit non-zero position wins.
        if self._state.adding and not self.street_position:
            self.street_position = next_street_position(self.club)
        super().save(*args, **kwargs)

    def status_on(self, date):
        if self.held_by_goal:
            return "held"
        if self.start_date and date < self.start_date:
            return "upcoming"
        if self.end_date and date > self.end_date:
            return "ended"
        return "live"

    def is_live_on(self, date):
        return self.status_on(date) == "live"

    def plain_entries(self):
        return self.entries.filter(outcome__isnull=True)

    def plain_rows(self):
        if hasattr(self, "plain_entry_rows"):
            return self.plain_entry_rows
        return list(self.plain_entries().prefetch_related("items__item"))

    @property
    def is_adventure(self):
        if hasattr(self, "has_root_prompt"):
            return self.has_root_prompt
        return self.prompts.filter(is_root=True).exists()


class DowntimeEntry(models.Model):
    club_path = "action__club"

    action = models.ForeignKey(DowntimeAction, on_delete=models.CASCADE, related_name="entries")
    outcome = models.ForeignKey(
        "AdventureOutcome", on_delete=models.CASCADE, null=True, blank=True, related_name="entries"
    )
    shown = models.BooleanField(default=True)
    label = models.CharField(max_length=200)
    weight = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    coins = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    order = models.PositiveIntegerField(default=0)
    flavour = models.CharField("flavor", max_length=200, blank=True, default="", db_default="")

    objects = ClubScopedManager()

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(weight__gte=1), name="downtime_entry_weight_min"),
            models.CheckConstraint(condition=Q(coins__gte=0), name="downtime_entry_coins_min"),
        ]

    def __str__(self):
        return self.label


class DowntimeEntryItem(models.Model):
    club_path = "entry__action__club"

    entry = models.ForeignKey(DowntimeEntry, on_delete=models.CASCADE, related_name="items")
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="downtime_entry_item_quantity_min"
            ),
        ]

    def __str__(self):
        return f"{self.quantity} x {self.item} for {self.entry}"


class DowntimeResult(models.Model):
    club_path = "character__club"

    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="downtime_results"
    )
    action = models.ForeignKey(DowntimeAction, on_delete=models.PROTECT, related_name="results")
    entry = models.ForeignKey(
        DowntimeEntry, null=True, blank=True, on_delete=models.SET_NULL, related_name="results"
    )
    ledger_entry = models.OneToOneField(
        "ledger.LedgerEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="downtime_result",
    )
    path = models.JSONField(default=list, blank=True)
    # Drawn position in [0, 1) across the wheel. Filled by the close-roll slice.
    roll = models.FloatField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created", "-id"]

    def __str__(self):
        return f"{self.character} on {self.action}"

    @property
    def builtin_flavour(self) -> str:
        return builtin_line(self.pk)


class DowntimePointRequest(models.Model):
    club_path = "club"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="downtime_point_requests"
    )
    requested_by = models.ForeignKey(
        "accounts.Membership", on_delete=models.CASCADE, related_name="downtime_point_requests"
    )
    characters = models.ManyToManyField("player_characters.Character", blank=True)
    points = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    note = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    decided_by = models.ForeignKey(
        "accounts.Membership",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="decided_downtime_requests",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.CheckConstraint(condition=Q(points__gte=1), name="downtime_request_points_min"),
        ]

    def __str__(self):
        return f"Request {self.pk}: {self.points} points"


class AdventurePrompt(models.Model):
    club_path = "action__club"

    action = models.ForeignKey(DowntimeAction, on_delete=models.CASCADE, related_name="prompts")
    text = models.TextField()
    order = models.PositiveIntegerField(default=0)
    is_root = models.BooleanField(default=False)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["action"], condition=Q(is_root=True), name="adventure_prompt_one_root"
            ),
        ]

    def __str__(self):
        return self.text


class AdventureOutcome(models.Model):
    club_path = "action__club"

    action = models.ForeignKey(DowntimeAction, on_delete=models.CASCADE, related_name="outcomes")

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.action} outcome {self.pk}"


class AdventureChoice(models.Model):
    club_path = "prompt__action__club"

    class GateKind(models.TextChoices):
        ITEM = "item", "Item"
        TAG = "tag", "Tag"
        ABILITY = "ability", "Ability"

    prompt = models.ForeignKey(AdventurePrompt, on_delete=models.CASCADE, related_name="choices")
    label = models.CharField(max_length=200)
    hint = models.CharField(max_length=200, blank=True)
    order = models.PositiveIntegerField(default=0)
    gate_kind = models.CharField(max_length=7, choices=GateKind, blank=True)
    gate_item = models.ForeignKey("items.Item", on_delete=models.PROTECT, null=True, blank=True)
    gate_tag = models.ForeignKey("items.ItemTag", on_delete=models.PROTECT, null=True, blank=True)
    gate_ability = models.CharField(
        max_length=12, choices=[(name, label) for name, _, label in ABILITIES], blank=True
    )
    gate_min = models.PositiveSmallIntegerField(null=True, blank=True)
    next_prompt = models.OneToOneField(
        AdventurePrompt,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="parent_choice",
    )
    outcome = models.OneToOneField(
        AdventureOutcome, on_delete=models.CASCADE, null=True, blank=True, related_name="choice"
    )

    objects = ClubScopedManager()

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(next_prompt__isnull=False, outcome__isnull=True)
                | Q(next_prompt__isnull=True, outcome__isnull=False),
                name="adventure_choice_exactly_one_target",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        gate_kind="",
                        gate_item__isnull=True,
                        gate_tag__isnull=True,
                        gate_ability="",
                        gate_min__isnull=True,
                    )
                    | Q(
                        gate_kind="item",
                        gate_item__isnull=False,
                        gate_tag__isnull=True,
                        gate_ability="",
                        gate_min__isnull=True,
                    )
                    | Q(
                        gate_kind="tag",
                        gate_item__isnull=True,
                        gate_tag__isnull=False,
                        gate_ability="",
                        gate_min__isnull=True,
                    )
                    | Q(
                        gate_kind="ability",
                        gate_item__isnull=True,
                        gate_tag__isnull=True,
                        gate_ability__in=[name for name, _, _ in ABILITIES],
                        gate_min__isnull=False,
                        gate_min__gte=GATE_MIN,
                        gate_min__lte=GATE_MAX,
                    )
                ),
                name="adventure_choice_gate_valid",
            ),
        ]

    def __str__(self):
        return self.label


@receiver(post_delete, sender=AdventureChoice)
def delete_choice_target(sender, instance, using, **kwargs):
    if instance.next_prompt_id is not None:
        AdventurePrompt.objects.using(using).filter(pk=instance.next_prompt_id).delete()
    else:
        AdventureOutcome.objects.using(using).filter(pk=instance.outcome_id).delete()


class AdventureRun(models.Model):
    club_path = "action__club"

    character = models.ForeignKey("player_characters.Character", on_delete=models.PROTECT)
    action = models.ForeignKey(DowntimeAction, on_delete=models.PROTECT, related_name="runs")
    current_prompt = models.ForeignKey(
        AdventurePrompt, on_delete=models.PROTECT, null=True, blank=True
    )
    result = models.OneToOneField(DowntimeResult, on_delete=models.SET_NULL, null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["character", "action"],
                condition=Q(result__isnull=True),
                name="adventure_run_one_unfinished",
            ),
            models.CheckConstraint(
                condition=Q(result__isnull=True) | Q(current_prompt__isnull=True),
                name="adventure_run_current_or_result",
            ),
        ]

    def __str__(self):
        return f"{self.character} on {self.action}"


class AdventureRunStep(models.Model):
    club_path = "run__action__club"

    run = models.ForeignKey(AdventureRun, on_delete=models.CASCADE, related_name="steps")
    prompt = models.ForeignKey(AdventurePrompt, on_delete=models.SET_NULL, null=True, blank=True)
    choice = models.ForeignKey(AdventureChoice, on_delete=models.SET_NULL, null=True, blank=True)
    order = models.PositiveIntegerField()
    prompt_text = models.TextField()
    choice_label = models.CharField(max_length=200)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(fields=["run", "order"], name="adventure_step_unique_order"),
        ]

    def __str__(self):
        return f"Step {self.order} for {self.run}"


class SavingGoal(models.Model):
    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="saving_goals")
    character = models.OneToOneField(
        "player_characters.Character", on_delete=models.CASCADE, related_name="saving_goal"
    )
    action = models.ForeignKey(
        DowntimeAction, on_delete=models.CASCADE, related_name="saving_goals"
    )
    set_at = models.DateTimeField(default=timezone.now, db_default=Now())

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.character} saves for {self.action}"
