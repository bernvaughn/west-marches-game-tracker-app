from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from sandbox import conf


class DemoSandboxManager(models.Manager):
    def for_user(self, user):
        """Return the live claimed sandbox of a visitor, or None."""
        if user is None or not getattr(user, "is_authenticated", False):
            return None
        return self.filter(visitor=user, claimed_at__isnull=False, ended_at__isnull=True).first()


class DemoSandbox(models.Model):
    slot = models.PositiveSmallIntegerField(unique=True)
    club = models.OneToOneField(
        "accounts.Club", on_delete=models.CASCADE, related_name="demo_sandbox"
    )
    visitor = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="demo_sandbox"
    )
    prepared_at = models.DateTimeField(default=timezone.now)
    claimed_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    ip_hash = models.CharField(max_length=64, blank=True, default="")
    write_count = models.PositiveIntegerField(default=0)
    seed_version = models.PositiveIntegerField(default=0)

    objects = DemoSandboxManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(slot__gte=1) & models.Q(slot__lte=conf.MAX_SLOTS),
                name="demo_sandbox_slot_range",
            )
        ]

    def __str__(self):
        return f"Demo slot {self.slot}"

    def expires_at(self):
        """When the sandbox expires, or None for a spare."""
        if self.claimed_at is None:
            return None
        idle = (self.last_seen_at or self.claimed_at) + timedelta(minutes=conf.idle_minutes())
        age = self.claimed_at + timedelta(hours=conf.max_hours())
        return min(idle, age)

    def is_expired(self, now):
        expires = self.expires_at()
        return expires is not None and now >= expires


class DemoIpClaim(models.Model):
    ip_hash = models.CharField(max_length=64, db_index=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    def __str__(self):
        return f"Demo claim {self.created_at:%Y-%m-%d %H:%M}"
