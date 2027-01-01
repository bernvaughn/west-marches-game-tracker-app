from django.db import models
from django.db.models import Q

from accounts.scoping import ClubScopedManager, ClubScopedQuerySet
from shops.buildings import Building
from shops.street_positions import next_street_position


class QuestQuerySet(ClubScopedQuerySet):
    def live_on(self, date):
        return self.filter(
            Q(start_date__isnull=True) | Q(start_date__lte=date),
            Q(end_date__isnull=True) | Q(end_date__gte=date),
            held_by_goal=False,
        )


class Quest(models.Model):
    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="quests")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    max_completions = models.PositiveIntegerField(null=True, blank=True)
    max_per_character = models.PositiveIntegerField(null=True, blank=True)
    is_starter = models.BooleanField(default=False, db_default=False)
    building = models.CharField(
        max_length=24, choices=Building.choices, default=Building.GUILD_HALL
    )
    street_position = models.PositiveSmallIntegerField(
        default=0, help_text="Lower numbers stand first on the street."
    )
    held_by_goal = models.BooleanField(default=False, db_default=False)
    created = models.DateTimeField(auto_now_add=True, null=True)

    objects = models.Manager.from_queryset(QuestQuerySet)()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # A new quest appends after the club's last place on the street (U243).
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


class QuestRequirement(models.Model):
    club_path = "quest__club"

    quest = models.ForeignKey(Quest, on_delete=models.CASCADE, related_name="requirements")
    item = models.ForeignKey("items.Item", on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1)

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.quantity} x {self.item} for {self.quest}"


class QuestReward(models.Model):
    club_path = "quest__club"

    quest = models.ForeignKey(Quest, on_delete=models.CASCADE, related_name="rewards")
    item = models.ForeignKey("items.Item", null=True, blank=True, on_delete=models.PROTECT)
    quantity = models.IntegerField(default=0)
    coins = models.IntegerField(default=0)
    downtime_points = models.PositiveIntegerField(default=0)

    objects = ClubScopedManager()

    def __str__(self):
        return f"Reward {self.pk} for {self.quest}"


class QuestCompletion(models.Model):
    club_path = "quest__club"

    quest = models.ForeignKey(Quest, on_delete=models.CASCADE, related_name="completions")
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="quest_completions"
    )
    date = models.DateField()
    created = models.DateTimeField(auto_now_add=True)
    # Downtime points of the reward held while downtime is off.
    # A club admin pays or clears them at switch-on.
    held_downtime_points = models.PositiveIntegerField(default=0)

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.character} completed {self.quest}"
