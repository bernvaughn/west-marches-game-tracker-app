from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.db.models.functions import text

from .scoping import ClubScopedManager


class HttpsURLField(models.URLField):
    """URLField that assumes HTTPS scheme to silence Django 6.0 deprecation warning."""

    def formfield(self, **kwargs):
        return super().formfield(**{"assume_scheme": "https", **kwargs})


try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover - Python < 3.9
    from backports.zoneinfo import ZoneInfo, ZoneInfoNotFoundError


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


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=100, blank=True)
    must_change_password = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(default=timezone.now)

    # The authentication form field is named "username" (Django's AuthenticationForm default),
    # but because USERNAME_FIELD = "email", that field expects an EMAIL ADDRESS.
    # This is a Django convention: the form field name stays "username" but the value
    # is matched against the USERNAME_FIELD (email). No custom form or backend needed.
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()

    def __str__(self):
        return self.display_name or self.email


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

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Membership(models.Model):
    club_path = "club"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="memberships")
    is_club_admin = models.BooleanField(default=False)
    is_game_master = models.BooleanField(default=False)
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "club"], name="unique_membership"),
        ]

    def __str__(self):
        return f"{self.user} @ {self.club}"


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

    club = models.ForeignKey(Club, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="messages")
    character = models.ForeignKey(
        "player_characters.Character", null=True, blank=True, on_delete=models.SET_NULL
    )
    body = models.TextField()
    kind = models.CharField(max_length=20, choices=Kind, default=Kind.MESSAGE)
    status = models.CharField(max_length=10, choices=Status, default=Status.OPEN)
    created = models.DateTimeField(auto_now_add=True)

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
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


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

    class Meta:
        ordering = ["-created"]

    def __str__(self):
        return f"SiteFeedback {self.pk} ({self.get_kind_display()})"


class ClubWeightSettings(models.Model):
    count_coin_weight = models.BooleanField(
        default=False,
        help_text="Count coins toward carrying weight at 50 coins per pound.",
        verbose_name="Count coin weight",
    )
    club = models.OneToOneField(
        on_delete=models.CASCADE,
        related_name="weight_settings",
        to="accounts.club",
    )

    class Meta:
        verbose_name_plural = "Club weight settings"

    def __str__(self):
        return f"ClubWeightSettings for {self.club}"


class ContainerOpening(models.Model):
    result = models.JSONField(default=list)
    created = models.DateTimeField(auto_now_add=True)
    character = models.ForeignKey(
        "player_characters.character", on_delete=models.PROTECT, related_name="container_openings"
    )
    container = models.ForeignKey(
        "items.item", on_delete=models.PROTECT, related_name="openings"
    )
    entry = models.OneToOneField(
        on_delete=models.PROTECT,
        related_name="opening",
        to="ledger.ledgerentry",
    )

    class Meta:
        verbose_name = "Container Opening"
        verbose_name_plural = "Container Openings"

    def __str__(self):
        return f"Container Opening for {self.container}"


class ContainerSlot(models.Model):
    chance_pct = models.PositiveSmallIntegerField(default=100)
    unknown = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    container = models.ForeignKey(
        "items.item", on_delete=models.CASCADE, related_name="slots"
    )

    class Meta:
        verbose_name = "Container Slot"
        verbose_name_plural = "Container Slots"

    def __str__(self):
        return f"Slot {self.position} in {self.container}"


class ContainerSlotOption(models.Model):
    slot = models.ForeignKey(
        "accounts.ContainerSlot", on_delete=models.CASCADE, related_name="options"
    )
    item = models.ForeignKey(
        "items.item", on_delete=models.PROTECT, related_name="options"
    )
    qty_min = models.PositiveSmallIntegerField(default=1)
    qty_max = models.PositiveSmallIntegerField(default=1)
    weight = models.PositiveSmallIntegerField(default=0)


class RecentItemPick(models.Model):
    membership = models.ForeignKey(
        "accounts.membership", on_delete=models.CASCADE, related_name="recent_picks"
    )
    item = models.ForeignKey("items.item", on_delete=models.CASCADE, related_name="recent_picks")
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Recent Item Pick"
        verbose_name_plural = "Recent Item Picks"

    def __str__(self):
        return f"{self.item} picked by {self.membership}"


class Enchantment(models.Model):
    name_pattern = models.CharField(
        help_text="Name of the generated item. Must contain {base} exactly once.",
        max_length=200
    )
    flat_cp = models.PositiveIntegerField(default=0, help_text="Flat price added per unit of the base item (U209).")
    rarity = models.CharField(
        blank=True,
        choices=[
            ('common', 'Common'),
            ('uncommon', 'Uncommon'),
            ('rare', 'Rare'),
            ('very_rare', 'Very rare'),
            ('legendary', 'Legendary')
        ],
        help_text="Magic rarity of the generated item. Blank means no rarity.",
        max_length=16,
    )
    description = models.TextField(blank=True)
    traits = models.TextField(blank=True)
    gm_details = models.TextField(blank=True, help_text="Only game masters and club admins see this.", verbose_name="GM-only details")
    no_starting_equipment = models.BooleanField(default=False, verbose_name="Not allowed as starting equipment")
    cannot_be_removed = models.BooleanField(default=False, help_text="Read from the enchantment; generated items carry no own column for it.")
    choice_label = models.CharField(blank=True, help_text="Label for the choice, such as 'Resistance type'. Required when choices exist.", max_length=100)
    choices = models.JSONField(blank=True, default=list, help_text="List of choice strings, such as ['Fire', 'Cold']. Empty means no choice.")
    retired = models.BooleanField(default=False, help_text="A retired enchantment cannot be used for new generated items (U213).")
    club = models.ForeignKey(
        on_delete=models.CASCADE,
        related_name='enchantments',
        to='accounts.club'
    )
    require_all = models.ManyToManyField(
        blank=True,
        related_name='enchantments_requiring_all',
        to='items.itemtag'
    )
    require_any = models.ManyToManyField(
        blank=True,
        related_name='enchantments_requiring_any',
        to='items.itemtag'
    )
    require_none = models.ManyToManyField(
        blank=True,
        related_name='enchantments_excluding',
        to='items.itemtag'
    )
    tags_added = models.ManyToManyField(
        blank=True,
        related_name='enchantments_adding',
        to='items.itemtag'
    )
    tags_removed = models.ManyToManyField(
        blank=True,
        related_name='enchantments_removing',
        to='items.itemtag'
    )

    class Meta:
        ordering = [django.db.models.functions.text.Lower('name_pattern')]

    def __str__(self):
        return self.name_pattern