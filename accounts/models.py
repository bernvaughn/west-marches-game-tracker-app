import secrets
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Now
from django.utils import timezone

from character_options.editions import CLUB_EDITION_CHOICES, DEFAULT_EDITION
from config import plans
from core.request_memo import memo

from .scoping import ClubScopedManager, ClubScopedQuerySet


class HttpsURLField(models.URLField):
    """URLField that assumes HTTPS scheme to silence Django 6.0 deprecation warning."""

    def formfield(self, **kwargs):
        return super().formfield(**{"assume_scheme": "https", **kwargs})


def default_timezone():
    """Return the default timezone string from settings."""
    return getattr(settings, "TIME_ZONE", "UTC")


def validate_timezone(value):
    """Validate that the value is a valid IANA timezone."""
    try:
        ZoneInfo(value)
    except ZoneInfoNotFoundError as e:
        raise ValidationError(f"Invalid timezone: {value}") from e


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra["is_staff"] = True
        extra["is_superuser"] = True
        user = self._create(email, password, **extra)
        if password:
            # Import inside method to avoid circular import with passwords module
            from .passwords import save_password_history

            save_password_history(user, password)
        return user


class Plan(models.TextChoices):
    FREE = plans.FREE, "Free"
    PLUS = plans.PLUS, "Plus"
    MAX = plans.MAX, "Max"
    UNLIMITED = plans.UNLIMITED, "Unlimited"


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=100, blank=True)
    must_change_password = models.BooleanField(default=False)
    # NULL means no expiry. Only read while must_change_password is True.
    temporary_password_expires_at = models.DateTimeField(null=True, blank=True)
    # Set when an invite sign-up must confirm its email. NULL means nothing to confirm.
    email_unconfirmed_since = models.DateTimeField(null=True, blank=True)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    plan = models.CharField(
        max_length=10, choices=Plan.choices, default=Plan.FREE, db_default=Plan.FREE
    )
    date_joined = models.DateTimeField(default=timezone.now)

    # The authentication form field is named "username" (Django's AuthenticationForm default),
    # but because USERNAME_FIELD = "email", that field expects an EMAIL ADDRESS.
    # This is a Django convention: the form field name stays "username" but the value
    # is matched against the USERNAME_FIELD (email). No custom form or backend needed.
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()

    def __str__(self):
        return self.display_name or "Member"


class Club(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    created = models.DateTimeField(auto_now_add=True)
    street_min_gap = models.PositiveSmallIntegerField(
        "Minimum empty buildings between shops", default=0
    )
    street_max_gap = models.PositiveSmallIntegerField(
        "Maximum empty buildings between shops", default=2
    )
    street_stall_gap = models.PositiveSmallIntegerField(
        "Minimum empty buildings before player stalls", default=1
    )
    timezone = models.CharField(
        max_length=64,
        default=default_timezone,
        validators=[validate_timezone],
        help_text="IANA timezone name (e.g., America/New_York)",
    )
    disabled_features = models.JSONField(
        default=list,
        blank=True,
        help_text="List of feature keys that are disabled for this club.",
    )
    pet_sale_percent = models.PositiveSmallIntegerField(
        "Pet sale percentage",
        default=50,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Percent of a pet's value paid to the owner when it is sold (0 to 100).",
    )

    # Upper bound 20 matches player_characters.xp_levels.MAX_LEVEL.
    starting_level = models.PositiveSmallIntegerField(
        "Suggested starting level",
        default=1,
        db_default=1,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    require_starting_level = models.BooleanField(
        "Require this level for new characters", default=False, db_default=False
    )
    # Set when an admin answers or ends the "most characters are above the starting level" notice.
    starting_level_notice_done_at = models.DateTimeField(null=True, blank=True, db_default=None)

    rules_edition = models.CharField(
        "Rules edition",
        max_length=4,
        choices=CLUB_EDITION_CHOICES,
        default=DEFAULT_EDITION,
    )

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="owned_clubs",
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    settings_saved_at = models.DateTimeField(null=True, blank=True)
    shop_checked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_archived(self):
        return self.archived_at is not None

    @property
    def delete_on(self):
        if self.archived_at is None:
            return None
        return self.archived_at + timedelta(days=plans.ARCHIVE_DAYS)


class ClubTransfer(models.Model):
    club_path = "club"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Canceled"
        EXPIRED = "expired", "Expired"

    club = models.ForeignKey(
        "Club", null=True, blank=True, on_delete=models.SET_NULL, related_name="transfers"
    )
    club_name = models.CharField(max_length=200)
    club_slug = models.SlugField()
    from_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="transfers_sent"
    )
    to_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="transfers_received"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="transfers_created"
    )
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_at = models.DateTimeField(null=True, blank=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["club", "status"], name="clubtransfer_club_status_idx")]

    def __str__(self):
        return f"{self.club_name}: {self.from_owner_id} to {self.to_owner_id} ({self.status})"

    def save(self, *args, **kwargs):
        if self.expires_at is None:
            self.expires_at = self.created_at + timedelta(days=plans.TRANSFER_ACCEPT_DAYS)
        super().save(*args, **kwargs)


def new_token():
    return secrets.token_urlsafe(24)


class ClubInviteLink(models.Model):
    club_path = "club"

    club = models.ForeignKey("Club", on_delete=models.CASCADE, related_name="invite_links")
    token = models.CharField(max_length=64, unique=True, default=new_token)
    label = models.CharField(max_length=100, blank=True, default="", db_default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now, db_default=Now())
    expires_at = models.DateTimeField()
    disabled_at = models.DateTimeField(null=True, blank=True)
    auto_approve = models.BooleanField(default=False, db_default=False)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Invite link for club {self.club_id} ({self.label or self.pk})"

    def is_live(self, now=None):
        now = now or timezone.now()
        return self.disabled_at is None and self.expires_at > now


class ClubPosterSettings(models.Model):
    club_path = "club"

    club = models.OneToOneField("Club", on_delete=models.CASCADE, related_name="poster_settings")
    # Stat keys the invite poster shows. No row means the default stats.
    stats = models.JSONField(default=list, blank=True)
    # The club's one line on the join sheet.
    tagline = models.CharField(max_length=120, blank=True, default="", db_default="")
    # Keys downtime, quests, shops. A value is "auto", "hide" or a row id.
    examples = models.JSONField(default=dict, blank=True, db_default={})
    updated_at = models.DateTimeField(auto_now=True)

    objects = ClubScopedManager()

    def __str__(self):
        return f"Poster settings for club {self.club_id}"


class JoinRequest(models.Model):
    club_path = "club"

    class Source(models.TextChoices):
        LINK = "link", "Invite link"
        EMAIL = "email", "Email offer"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"
        EXPIRED = "expired", "Expired"

    club = models.ForeignKey("Club", on_delete=models.CASCADE, related_name="join_requests")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="join_requests"
    )
    source = models.CharField(
        max_length=10, choices=Source.choices, default=Source.LINK, db_default=Source.LINK
    )
    link = models.ForeignKey(
        ClubInviteLink, null=True, blank=True, on_delete=models.SET_NULL, related_name="requests"
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_default=Status.PENDING
    )
    is_game_master = models.BooleanField(default=False, db_default=False)
    is_club_admin = models.BooleanField(default=False, db_default=False)
    character_name = models.CharField(max_length=200, blank=True, default="", db_default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(default=timezone.now, db_default=Now())
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    expires_at = models.DateTimeField(null=True, blank=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["club", "status"], name="joinrequest_club_status_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["club", "user"],
                condition=models.Q(status="pending"),
                name="joinrequest_one_pending",
            )
        ]

    def __str__(self):
        return f"{self.user_id} to club {self.club_id} ({self.source}, {self.status})"

    def is_expired(self, now=None):
        now = now or timezone.now()
        return self.expires_at is not None and self.expires_at <= now


class MembershipQuerySet(ClubScopedQuerySet):
    def current(self):
        """Memberships that have not been deactivated."""
        return self.filter(deactivated_at__isnull=True)


class Membership(models.Model):
    club_path = "club"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="memberships")
    is_club_admin = models.BooleanField(default=False)
    is_game_master = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    seen_before_today = models.DateTimeField(null=True, blank=True)
    first_steps_dismissed_at = models.DateTimeField(null=True, blank=True)
    timezone_notice_done_at = models.DateTimeField(null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)
    deactivated_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Reason(models.TextChoices):
        LEFT = "left", "Left"
        REMOVED = "removed", "Removed"

    deactivated_reason = models.CharField(
        max_length=10, choices=Reason, blank=True, default="", db_default=""
    )
    deactivated_note = models.TextField(blank=True, default="", db_default="")  # club admins only

    objects = models.Manager.from_queryset(MembershipQuerySet)()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "club"], name="unique_membership"),
        ]

    def __str__(self):
        return f"{self.user} @ {self.club}"

    def reactivate(self):
        """Give access back. Roles stay off until an admin sets them again."""
        self.deactivated_at = self.deactivated_by = None
        self.deactivated_reason = self.deactivated_note = ""
        self.save(
            update_fields=[
                "deactivated_at",
                "deactivated_by",
                "deactivated_reason",
                "deactivated_note",
            ]
        )


class NavPin(models.Model):
    """A link a GM or club admin pinned on the club home (U572).

    One row per (membership, url_name). Pins are per membership, so a GM's
    pins in club A never show in club B. A row stays in the database when its
    link becomes invisible; it is just hidden until the link comes back.
    """

    club_path = "membership__club"

    membership = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="nav_pins")
    url_name = models.CharField(max_length=100)
    position = models.PositiveSmallIntegerField(default=0, db_default=0)

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["membership", "url_name"], name="unique_nav_pin")
        ]

    def __str__(self):
        return f"{self.membership_id} pinned {self.url_name}"


class HintDismissal(models.Model):
    """A member hid one dashboard hint, for themselves or for one character."""

    club_path = "club"

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="hint_dismissals")
    membership = models.ForeignKey(
        Membership, on_delete=models.CASCADE, related_name="hint_dismissals"
    )
    character = models.ForeignKey(
        "player_characters.Character",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="hint_dismissals",
    )
    key = models.CharField(max_length=64)
    dismissed_at = models.DateTimeField(default=timezone.now, db_default=Now())

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["membership", "character", "key"],
                condition=models.Q(character__isnull=False),
                name="accounts_hint_unique_character",
            ),
            models.UniqueConstraint(
                fields=["membership", "key"],
                condition=models.Q(character__isnull=True),
                name="accounts_hint_unique_member",
            ),
        ]

    def __str__(self):
        return f"{self.membership_id} hid {self.key}"


class WhitelistEntry(models.Model):
    club_path = "club"

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="whitelist")
    email = models.EmailField()
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        verbose_name_plural = "whitelist entries"
        constraints = [
            models.UniqueConstraint(fields=["club", "email"], name="unique_whitelist_email"),
        ]

    def __str__(self):
        return f"{self.email} ({self.club})"


class Message(models.Model):
    club_path = "club"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        HANDLED = "handled", "Handled"
        CLOSED = "closed", "Closed"

    class Kind(models.TextChoices):
        MESSAGE = "message", "Message"
        STOCK_REQUEST = "stock_request", "Stock request"
        STARTING_REQUEST = "starting_request", "Starting request"
        MAGIC_ITEM_REQUEST = "magic_item_request", "Magic item request"
        REWARD_REQUEST = "reward_request", "Rewards earned in play"

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="messages")
    character = models.ForeignKey(
        "player_characters.Character", null=True, blank=True, on_delete=models.SET_NULL
    )
    body = models.TextField()
    kind = models.CharField(max_length=20, choices=Kind, default=Kind.MESSAGE)
    status = models.CharField(max_length=10, choices=Status, default=Status.OPEN)
    created = models.DateTimeField(auto_now_add=True)
    reply = models.TextField(blank=True, default="", db_default="")
    replied_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="message_replies",
    )
    replied_at = models.DateTimeField(null=True, blank=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"Message {self.pk} from {self.sender}"


class PasswordHistory(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="password_history")
    password_hash = models.CharField(max_length=128)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created"]
        indexes = [
            models.Index(fields=["user", "-created"]),
        ]

    def __str__(self):
        return f"Password history for {self.user} at {self.created}"


class SiteSettings(models.Model):
    donate_url = HttpsURLField(blank=True)

    class Meta:
        verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return memo(("site_settings",), lambda: cls.objects.get_or_create(pk=1)[0])


class SiteFeedback(models.Model):
    """A site-level bug report or feature request from any logged-in user.

    Goes to site admins (superusers), not to club admins. Club-scoped
    messages stay on the Message model.
    """

    class Kind(models.TextChoices):
        BUG = "bug", "Bug report"
        FEATURE = "feature", "Feature request"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        HANDLED = "handled", "Handled"
        CLOSED = "closed", "Closed"

    class Source(models.TextChoices):
        FORM = "form", "Form"
        AGENT = "agent", "Agent"
        ERROR = "error", "Error"

    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="site_feedback"
    )
    club = models.ForeignKey(
        Club, on_delete=models.SET_NULL, null=True, blank=True, related_name="site_feedback"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.BUG)
    body = models.TextField()
    page_url = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.FORM)
    created = models.DateTimeField(auto_now_add=True)
    dev_link = models.URLField(max_length=500, blank=True, db_default="")
    status_note = models.CharField(max_length=500, blank=True, db_default="")
    status_changed_at = models.DateTimeField(null=True, blank=True)
    status_changed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    status_changed_by_token = models.ForeignKey(
        "agent_access.SiteFeedbackToken",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    # Fields for reports that the site files by itself after a server error.
    error_key = models.CharField(max_length=64, blank=True, db_default="", db_index=True)
    error_count = models.PositiveIntegerField(default=0, db_default=0)
    last_seen = models.DateTimeField(null=True, blank=True)
    app_version = models.CharField(max_length=40, blank=True, db_default="")
    previous_report = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"SiteFeedback {self.pk} ({self.get_kind_display()})"

    @property
    def changed_by_label(self):
        return _changed_by_label(self.status_changed_by, self.status_changed_by_token)


def _changed_by_label(user, token):
    """Name who changed a status. Never the email address."""
    if token is not None:
        return f"agent token {token.label}"
    if user is not None:
        return user.display_name or f"User {user.pk}"
    return "unknown"


class SiteFeedbackStatusChange(models.Model):
    """One row per status change on a site feedback item."""

    feedback = models.ForeignKey(
        SiteFeedback, on_delete=models.CASCADE, related_name="status_changes"
    )
    from_status = models.CharField(max_length=10, choices=SiteFeedback.Status.choices)
    to_status = models.CharField(max_length=10, choices=SiteFeedback.Status.choices)
    note = models.CharField(max_length=500, blank=True)
    dev_link = models.URLField(max_length=500, blank=True)
    changed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    changed_by_token = models.ForeignKey(
        "agent_access.SiteFeedbackToken",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created", "id"]

    def __str__(self):
        return f"{self.from_status} -> {self.to_status}"

    @property
    def changed_by_label(self):
        return _changed_by_label(self.changed_by, self.changed_by_token)


class StarterPiece(models.Model):
    """Tracks one piece of starter content for a new club."""

    KEY_CHOICES = [
        ("downtime", "Downtime action"),
        ("adventure", "Mini adventure"),
        ("quest", "Quest"),
        ("map", "Map"),
        ("rumour", "Rumor"),
        ("goal", "Goal"),
    ]
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("seeded", "Seeded"),
        ("skipped", "Skipped"),
    ]

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="starter_pieces")
    key = models.CharField(max_length=20, choices=KEY_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    changed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["club", "key"], name="starter_piece_club_key"),
        ]

    def __str__(self):
        return f"{self.club_id}:{self.key}={self.status}"
