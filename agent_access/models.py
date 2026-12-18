from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.db import models
from django.db.models import Q
from django.utils import timezone

from accounts.scoping import ClubScopedManager


class AgentConnection(models.Model):
    club_path = "club"

    class Kind(models.TextChoices):
        OAUTH = "oauth", "OAuth"
        TOKEN = "token", "Token"

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="agent_connections"
    )
    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="agent_connections"
    )
    label = models.CharField(max_length=200, blank=True)
    kind = models.CharField(max_length=10, choices=Kind, default=Kind.OAUTH)
    token_hash = models.CharField(max_length=128, blank=True, db_index=True)
    token_prefix = models.CharField(max_length=16, blank=True)
    oauth_application = models.ForeignKey(
        settings.OAUTH2_PROVIDER_APPLICATION_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    objects = ClubScopedManager()

    def __str__(self):
        return self.label or f"Connection {self.pk}"

    @property
    def proposed_by_label(self):
        who = self.user.display_name or "Unknown user"
        return f"{who} - {self.label}" if self.label else who

    @property
    def is_expired(self):
        """Check if the token has expired."""
        from django.utils import timezone

        if self.expires_at is None:
            return False
        return timezone.now() >= self.expires_at


class TokenAuditLog(models.Model):
    """Audit log for token lifecycle events and proposed changes."""

    class Action(models.TextChoices):
        CREATE = "create", "Create"
        USE = "use", "Use"
        REVOKE = "revoke", "Revoke"
        EXPIRE = "expire", "Expire"
        PROPOSE = "propose", "Propose"
        APPROVE = "approve", "Approve"
        REJECT = "reject", "Reject"
        UNDO = "undo", "Undo"
        EDIT = "edit", "Edit"
        CHANGE = "change", "Change"
        FEATURE_REQUEST = "feature_request", "Feature request"

    action = models.CharField(max_length=20, choices=Action.choices)
    connection = models.ForeignKey(
        AgentConnection, on_delete=models.CASCADE, related_name="audit_logs"
    )
    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="token_audit_logs"
    )
    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="token_audit_logs"
    )
    timestamp = models.DateTimeField(auto_now_add=True)
    metadata = models.JSONField(blank=True, default=dict)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["action"], name="tokenauditlog_action_idx"),
            models.Index(fields=["user"], name="tokenauditlog_user_idx"),
            models.Index(fields=["club"], name="tokenauditlog_club_idx"),
            models.Index(fields=["timestamp"], name="tokenauditlog_timestamp_idx"),
        ]

    def __str__(self):
        return f"{self.action} - {self.user} @ {self.club} at {self.timestamp}"


class ProposedBatch(models.Model):
    club_path = "club"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        DISCARDED = "discarded", "Discarded"
        REVERSED = "reversed", "Reversed"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="proposed_batches"
    )
    connection = models.ForeignKey(
        AgentConnection, on_delete=models.CASCADE, related_name="batches"
    )
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="+")
    date = models.DateField()
    idempotency_key = models.CharField(max_length=200)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    source_notes = models.TextField(blank=True)
    created = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    confirmed_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reversed_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "proposed batches"
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "idempotency_key"], name="unique_batch_idempotency"
            )
        ]

    def __str__(self):
        return f"Batch {self.pk} ({self.status})"


class ProposedItem(models.Model):
    club_path = "club"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="proposed_items"
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    tags = models.JSONField(default=list, blank=True)
    details = models.TextField(blank=True)
    gm_details = models.TextField(
        blank=True,
        verbose_name="GM-only details",
        help_text=(
            "Only game masters and club admins see this. Use it for secrets, such as a curse."
        ),
    )
    value_cp = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    approved_item = models.ForeignKey(
        "items.Item", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    batch = models.ForeignKey(
        ProposedBatch, null=True, blank=True, on_delete=models.CASCADE, related_name="new_items"
    )
    connection = models.ForeignKey(
        AgentConnection,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="proposed_items",
    )
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    def __str__(self):
        return self.name


class ProposedLine(models.Model):
    club_path = "batch__club"

    batch = models.ForeignKey(ProposedBatch, on_delete=models.CASCADE, related_name="lines")
    character = models.ForeignKey("player_characters.Character", on_delete=models.CASCADE)
    item = models.ForeignKey("items.Item", null=True, blank=True, on_delete=models.CASCADE)
    proposed_item = models.ForeignKey(
        ProposedItem, null=True, blank=True, on_delete=models.CASCADE, related_name="lines"
    )
    date = models.DateField(null=True, blank=True)
    quantity = models.IntegerField(default=0)
    coins = models.IntegerField(default=0)
    note = models.TextField(blank=True)
    # An enchanted line keeps its base in ``item``; confirm makes the generated item.
    enchantment = models.ForeignKey(
        "items.Enchantment",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    enchantment_choice = models.CharField(max_length=100, blank=True)

    objects = ClubScopedManager()

    def __str__(self):
        return f"Proposed line {self.pk}"

    @property
    def result_name(self):
        """Name of the item an enchanted line will award, or None for other lines."""
        if not (self.enchantment_id and self.item_id):
            return None
        from items.enchanting import generated_name

        name = generated_name(self.item, self.enchantment, self.enchantment_choice)
        return f"{name} (from {self.item.name})"


class ProposedChange(models.Model):
    club_path = "club"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        REVERSED = "reversed", "Reversed"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="proposed_changes"
    )
    connection = models.ForeignKey(
        AgentConnection, on_delete=models.CASCADE, related_name="proposed_changes"
    )
    kind = models.CharField(max_length=50)
    payload = models.JSONField()
    before = models.JSONField(default=dict)
    applied = models.JSONField(default=dict)
    note = models.TextField(blank=True, max_length=2000)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    approved_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    rejected_at = models.DateTimeField(null=True, blank=True)
    reversed_by = models.ForeignKey(
        "accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reversed_at = models.DateTimeField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=200, blank=True)
    edited_payload = models.JSONField(null=True, blank=True, default=None)
    replaced_edits = models.JSONField(null=True, blank=True, default=None)
    decision_note = models.TextField(blank=True, max_length=2000)
    site_feedback = models.ForeignKey(
        "accounts.SiteFeedback",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    site_feedback_sent_at = models.DateTimeField(null=True, blank=True)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
    )
    temp_id = models.CharField(max_length=40, blank=True)
    revision = models.PositiveIntegerField(default=0)
    changed_at = models.DateTimeField(null=True, blank=True)
    target_content_type = models.ForeignKey(
        "contenttypes.ContentType",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    target = GenericForeignKey("target_content_type", "target_id")
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created", "-id"]
        indexes = [
            models.Index(fields=["club", "status"], name="proposedchange_club_status_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="unique_change_idempotency",
            ),
            models.UniqueConstraint(
                fields=["parent", "temp_id"],
                condition=~Q(temp_id="") & Q(parent__isnull=False),
                name="unique_proposedchange_parent_temp_id",
            ),
        ]

    def __str__(self):
        return f"Change {self.pk} ({self.kind}, {self.status})"

    @property
    def effective_payload(self):
        """The admin's edited payload if edits were saved, else the original payload.

        The original ``payload`` is never overwritten; ``edited_payload`` (when set)
        takes precedence for apply, undo and diff.
        """
        if self.edited_payload is not None:
            return self.edited_payload
        return self.payload


class SiteFeedbackToken(models.Model):
    """A site-level token for the development agent. It belongs to no club.

    Only a site admin (superuser) creates one. Club code never sees it.
    """

    label = models.CharField(max_length=100)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="site_feedback_tokens"
    )
    token_hash = models.CharField(max_length=128, unique=True, db_index=True)
    token_prefix = models.CharField(max_length=16)
    created = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return self.label

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_live(self):
        creator = self.created_by
        return (
            self.revoked_at is None
            and not self.is_expired
            and creator.is_active
            and creator.is_superuser
        )


class SiteFeedbackTokenAudit(models.Model):
    """One row per create, call, revoke or expire of a site feedback token."""

    class Action(models.TextChoices):
        CREATE = "create", "Create"
        CALL = "call", "Call"
        REVOKE = "revoke", "Revoke"
        EXPIRE = "expire", "Expire"

    token = models.ForeignKey(SiteFeedbackToken, on_delete=models.CASCADE, related_name="audits")
    action = models.CharField(max_length=20, choices=Action.choices)
    tool = models.CharField(max_length=100, blank=True, db_default="")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    timestamp = models.DateTimeField(auto_now_add=True)
    metadata = models.JSONField(blank=True, default=dict)

    class Meta:
        ordering = ["-timestamp"]
        indexes = [
            models.Index(fields=["token", "timestamp"], name="sftokenaudit_token_ts_idx"),
        ]

    def __str__(self):
        return f"{self.action} {self.token_id} at {self.timestamp}"
