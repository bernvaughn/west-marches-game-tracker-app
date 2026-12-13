from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q


class DowntimeEntry(models.Model):
    club_path = models.CharField(max_length=200, null=True, blank=True)
    action = models.ForeignKey("DowntimeAction", on_delete=models.CASCADE, related_name="entries")
    label = models.CharField(max_length=200)
    weight = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    coins = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    order = models.PositiveIntegerField(default=0)
    outcome = models.ForeignKey(
        "AdventureOutcome", on_delete=models.SET_NULL, null=True, blank=True, related_name="entries"
    )
    shown = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(weight__gte=1), name="downtime_entry_weight_min"),
            models.CheckConstraint(condition=Q(coins__gte=0), name="downtime_entry_coins_min"),
        ]

    def clean(self):
        super().clean()
        if self.weight is not None and self.weight < 1:
            raise ValidationError(
                {"weight": ["Weight must be at least 1. (downtime_entry_weight_min)"]},
                code="downtime_entry_weight_min",
            )
        if self.coins is not None and self.coins < 0:
            raise ValidationError(
                {"coins": ["Coins cannot be negative. (downtime_entry_coins_min)"]},
                code="downtime_entry_coins_min",
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class DowntimeEntryItem(models.Model):
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    entry = models.ForeignKey("DowntimeEntry", on_delete=models.CASCADE, related_name="items")
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["id"]


class DowntimePointEntry(models.Model):
    class Kind(models.TextChoices):
        AWARD = "award", "Award"
        REMOVE = "remove", "Remove"
        SPEND = "spend", "Spend"
        REQUEST = "request", "Request"

    delta = models.IntegerField()
    note = models.TextField(blank=True)
    date = models.DateField(auto_now_add=True)
    kind = models.CharField(choices=Kind.choices, max_length=10)
    source = models.CharField(blank=True, max_length=200)
    created = models.DateTimeField(auto_now_add=True)
    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.PROTECT,
        related_name="downtime_point_entries",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, blank=True, null=True, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        ordering = ["-date", "-id"]


class DowntimePointRequestManager(models.Manager):
    def for_club(self, club):
        return self.filter(club=club)


class DowntimePointRequest(models.Model):
    points = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    note = models.TextField(blank=True)
    status = models.CharField(
        choices=[("pending", "Pending"), ("approved", "Approved"), ("declined", "Declined")],
        default="pending",
        max_length=10,
    )
    decided_at = models.DateTimeField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    characters = models.ManyToManyField("player_characters.Character", blank=True)
    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="downtime_point_requests"
    )
    decided_by = models.ForeignKey(
        "accounts.Membership",
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="decided_downtime_requests",
    )
    requested_by = models.ForeignKey(
        "accounts.Membership", on_delete=models.CASCADE, related_name="downtime_point_requests"
    )

    objects = DowntimePointRequestManager()

    class Meta:
        ordering = ["-created"]


class DowntimeResult(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    character = models.ForeignKey("player_characters.Character", on_delete=models.PROTECT)
    action = models.ForeignKey("DowntimeAction", on_delete=models.PROTECT)
    entry = models.ForeignKey("DowntimeEntry", on_delete=models.SET_NULL, null=True)
    ledger_entry = models.ForeignKey("ledger.LedgerEntry", on_delete=models.SET_NULL, null=True)
    path = models.JSONField(default=list)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]


class DowntimeAction(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    cost = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    start_date = models.DateField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)
    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="downtime_actions"
    )

    class Meta:
        ordering = ["name"]

    def is_live_on(self, date):
        return self.status_on(date) == "live"

    def status_on(self, date):
        if self.start_date and date < self.start_date:
            return "upcoming"
        if self.end_date and date > self.end_date:
            return "ended"
        return "live"

    def is_adventure(self):
        return self.adventure_prompts.filter(is_root=True).exists()

    def with_plain_entries(self):
        return self.entries.filter(outcome__isnull=True)


class AdventurePrompt(models.Model):
    club_path = models.CharField(max_length=200, null=True, blank=True)
    action = models.ForeignKey(
        "DowntimeAction", on_delete=models.SET_NULL, null=True, related_name="adventure_prompts"
    )
    text = models.TextField(null=True)
    order = models.IntegerField()
    is_root = models.BooleanField(default=False)

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(
                fields=["action", "is_root"],
                condition=Q(is_root=True),
                name="adventure_prompt_one_root_per_action",
            ),
            models.CheckConstraint(
                condition=Q(is_root=False) | Q(action__isnull=False),
                name="adventure_prompt_not_root",
            ),
        ]

    def __str__(self):
        return f"{self.action} - Prompt {self.order}"

    def clean(self):
        if self.is_root and self.action:
            qs = AdventurePrompt.objects.filter(action=self.action, is_root=True)
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError(
                    {
                        "is_root": [
                            "Only one root prompt allowed per action."
                            " (adventure_prompt_one_root_per_action)"
                        ]
                    },
                    code="adventure_prompt_one_root_per_action",
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class AdventureChoice(models.Model):
    GATE_KIND_CHOICES = [
        ("item", "Item"),
        ("tag", "Tag"),
        ("ability", "Ability"),
    ]

    club_path = models.CharField(max_length=200, null=True, blank=True)
    prompt = models.ForeignKey(
        "AdventurePrompt", on_delete=models.SET_NULL, null=True, related_name="choices"
    )
    label = models.CharField(max_length=200, null=True, blank=True)
    hint = models.CharField(max_length=200, null=True, blank=True)
    order = models.IntegerField()
    gate_kind = models.CharField(max_length=10, choices=GATE_KIND_CHOICES, null=True, blank=True)
    gate_item = models.ForeignKey(
        "items.Item", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    gate_tag = models.ForeignKey(
        "items.ItemTag", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    gate_ability = models.CharField(max_length=100, null=True, blank=True)
    gate_min = models.SmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(30)]
    )
    next_prompt = models.ForeignKey(
        "AdventurePrompt",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="parent_choice",
    )
    outcome = models.ForeignKey(
        "AdventureOutcome", on_delete=models.SET_NULL, null=True, blank=True, related_name="choice"
    )

    class Meta:
        ordering = ["order"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(gate_kind="item")
                    & Q(gate_item__isnull=False)
                    & Q(gate_tag__isnull=True)
                    & Q(gate_ability__isnull=True)
                    & Q(gate_min__isnull=True)
                    | Q(gate_kind="tag")
                    & Q(gate_tag__isnull=False)
                    & Q(gate_item__isnull=True)
                    & Q(gate_ability__isnull=True)
                    & Q(gate_min__isnull=True)
                    | Q(gate_kind="ability")
                    & Q(gate_ability__isnull=False)
                    & Q(gate_min__gte=1)
                    & Q(gate_min__lte=30)
                    & Q(gate_item__isnull=True)
                    & Q(gate_tag__isnull=True)
                    | (Q(gate_kind__isnull=True) | Q(gate_kind=""))
                    & Q(gate_item__isnull=True)
                    & Q(gate_tag__isnull=True)
                    & Q(gate_ability__isnull=True)
                    & Q(gate_min__isnull=True)
                ),
                name="adventure_choice_gate_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(next_prompt__isnull=False) & Q(outcome__isnull=True)
                    | Q(next_prompt__isnull=True) & Q(outcome__isnull=False)
                    | Q(next_prompt__isnull=True) & Q(outcome__isnull=True)
                ),
                name="adventure_choice_exactly_one_target",
            ),
        ]

    def __str__(self):
        return f"{self.prompt} - Choice {self.order}"

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        valid_gate_kinds = ["item", "tag", "ability", "", None]
        if self.gate_kind not in valid_gate_kinds:
            raise ValidationError(
                {
                    "gate_kind": [
                        f"Invalid gate kind: {self.gate_kind}. (adventure_choice_gate_kind_valid)"
                    ]
                },
                code="adventure_choice_gate_kind_valid",
            )


class AdventureOutcome(models.Model):
    club_path = models.CharField(max_length=200, null=True, blank=True)
    action = models.ForeignKey(
        "DowntimeAction",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="adventure_outcomes",
    )
    text = models.TextField()
    weight = models.IntegerField()
    order = models.IntegerField()

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return f"{self.action} - Outcome {self.order}"


class AdventureRun(models.Model):
    club_path = models.CharField(max_length=200, null=True, blank=True)
    character = models.ForeignKey("player_characters.Character", on_delete=models.PROTECT)
    action = models.ForeignKey("DowntimeAction", on_delete=models.PROTECT)
    current_prompt = models.ForeignKey(
        "AdventurePrompt", on_delete=models.SET_NULL, null=True, blank=True
    )
    result = models.ForeignKey("DowntimeResult", on_delete=models.SET_NULL, null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(current_prompt__isnull=False, result__isnull=False),
                name="adventure_run_current_and_result",
            ),
            models.UniqueConstraint(
                fields=["character", "action"],
                condition=Q(result__isnull=True),
                name="adventure_run_one_unfinished",
            ),
        ]

    def __str__(self):
        return f"{self.character} - {self.action}"

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.current_prompt_id is not None and self.result_id is not None:
            raise ValidationError(
                {
                    "current_prompt": [
                        "Cannot have both current_prompt and result set."
                        " (adventure_run_current_and_result)"
                    ]
                },
                code="adventure_run_current_and_result",
            )


class AdventureRunStep(models.Model):
    club_path = models.CharField(max_length=200, null=True, blank=True)
    run = models.ForeignKey("AdventureRun", on_delete=models.CASCADE, related_name="steps")
    order = models.IntegerField()
    prompt_text = models.CharField(max_length=500, null=True, blank=True)
    choice_label = models.CharField(max_length=200, null=True, blank=True)

    class Meta:
        ordering = ["run", "order"]
        constraints = [
            models.CheckConstraint(condition=Q(order__gte=1), name="adventure_run_step_order_min"),
        ]

    def __str__(self):
        return f"Step {self.order} for {self.run}"

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.order is not None and self.order < 1:
            raise ValidationError(
                {"order": ["Order must be at least 1. (adventure_run_step_order_min)"]},
                code="adventure_run_step_order_min",
            )
