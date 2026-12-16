from django.conf import settings
from django.db import models
from django.db.models.functions import Now
from django.utils import timezone


class UsedFormToken(models.Model):
    """A one-time form token a person already used. See ``core.once``."""

    token = models.CharField(max_length=64)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    created = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "token"], name="core_usedformtoken_user_token_uniq"
            )
        ]

    def __str__(self):
        return f"form token used by user {self.user_id}"


class ClubCatchUp(models.Model):
    """A record that a club has had one catch-up entry. See ``core.catch_up``."""

    SOURCE_CHOICES = [("command", "Command"), ("manual", "Manual")]

    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="catch_ups")
    key = models.CharField(max_length=64)
    recorded_at = models.DateTimeField(default=timezone.now, db_default=Now())
    source = models.CharField(
        max_length=16, choices=SOURCE_CHOICES, default="command", db_default="command"
    )
    app_version = models.CharField(max_length=64, blank=True, default="", db_default="")

    class Meta:
        ordering = ["club_id", "key"]
        constraints = [
            models.UniqueConstraint(fields=["club", "key"], name="core_clubcatchup_club_key_uniq")
        ]

    def __str__(self):
        return f"{self.club_id}: {self.key}"
