from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q
from django.utils import timezone

from accounts.names import person_name
from accounts.scoping import ClubScopedManager
from ledger.models import AppendOnlyManager, AppendOnlyModel

NEW_CLUB_AWARD_POINTS = 5
DEFAULT_RSVP_POINTS = 1
DEFAULT_PERSONALITY_BONUS_POINTS = 1
DEFAULT_APPEARANCE_BONUS_POINTS = 1
DEFAULT_NEW_CHARACTER_POINTS = 2


class PlaySession(models.Model):
    """A single scheduled play session."""

    club_path = "club"

    club = models.ForeignKey(
        "accounts.Club", on_delete=models.CASCADE, related_name="play_sessions"
    )
    title = models.CharField(max_length=200)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    recap = models.TextField(blank=True)
    gm_notes = models.TextField("GM notes", blank=True)
    cancelled = models.BooleanField(default=False)
    cancel_reason = models.CharField(max_length=300, blank=True, default="", db_default="")
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["starts_at"]
        indexes = [
            models.Index(fields=["club", "starts_at"]),
        ]
        constraints = [
            CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(ends_at__gte=models.F("starts_at")),
                name="session_ends_after_starts",
            ),
        ]

    def __str__(self):
        return f"{self.title} ({self.starts_at:%Y-%m-%d %H:%M})"


class PlayerRSVP(models.Model):
    """A player's RSVP to a session, one per (session, membership).

    Answers are per player, not per character. Existing per-character
    ``SessionRSVP`` rows were merged into this model by the
    ``0004_merge_rsvps_to_player`` data migration.
    """

    club_path = "session__club"

    class Answer(models.TextChoices):
        YES = "yes", "Yes"
        MAYBE = "maybe", "Maybe"
        NO = "no", "No"

    session = models.ForeignKey(PlaySession, on_delete=models.CASCADE, related_name="player_rsvps")
    member = models.ForeignKey(
        "accounts.Membership",
        on_delete=models.CASCADE,
        related_name="player_rsvps",
    )
    answer = models.CharField(max_length=5, choices=Answer.choices)
    answered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="answered_player_rsvps",
    )
    answered_at = models.DateTimeField(default=timezone.now)
    points_paid_at = models.DateTimeField(null=True, blank=True, editable=False)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["session", "member"], name="unique_session_member_rsvp"
            ),
        ]

    def __str__(self):
        return f"{self.member} -> {self.session}: {self.get_answer_display()}"


class AttendanceHint(models.Model):
    """A player's hint that they are bringing a character to a session.

    Only pre-ticks the attendance checkbox for the manager; never creates a
    ``SessionAttendance`` row. Deleted when attendance is confirmed.
    """

    club_path = "session__club"

    session = models.ForeignKey(
        PlaySession, on_delete=models.CASCADE, related_name="attendance_hints"
    )
    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="attendance_hints",
    )
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    def __str__(self):
        return f"{self.character} brought to {self.session}"


class SessionAttendance(models.Model):
    """A character's attendance at a session."""

    club_path = "session__club"

    session = models.ForeignKey(PlaySession, on_delete=models.CASCADE, related_name="attendance")
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="session_attendance"
    )
    played = models.BooleanField()
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="confirmed_attendance",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    table = models.ForeignKey(
        "SessionTable",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="seats",
    )

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["session", "character"], name="unique_session_character_attendance"
            ),
        ]

    def __str__(self):
        status = "played" if self.played else "absent"
        return f"{self.character} @ {self.session}: {status}"


class AttendanceChange(AppendOnlyModel):
    """Append-only history of attendance corrections."""

    club_path = "session__club"

    session = models.ForeignKey(
        PlaySession, on_delete=models.PROTECT, related_name="attendance_changes"
    )
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="attendance_changes"
    )
    old_played = models.BooleanField(null=True)
    new_played = models.BooleanField()
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="attendance_changes_made",
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyManager()

    class Meta:
        ordering = ["-changed_at"]

    def __str__(self):
        return f"Attendance change for {self.character} @ {self.session}"


class SessionAward(models.Model):
    """Downtime points awarded for attending a session."""

    club_path = "session__club"

    session = models.ForeignKey(PlaySession, on_delete=models.CASCADE, related_name="awards")
    character = models.ForeignKey(
        "player_characters.Character", on_delete=models.PROTECT, related_name="session_awards"
    )
    points = models.PositiveSmallIntegerField()
    # Target points wanted but held, not paid, while downtime is off. None = nothing held.
    held_points = models.PositiveSmallIntegerField(null=True, blank=True)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["session", "character"], name="unique_session_character_award"
            ),
        ]

    def __str__(self):
        return f"{self.points} pts for {self.character} @ {self.session}"


class SessionRsvpAward(models.Model):
    """Downtime points earned by a character for its owner's RSVP."""

    club_path = "session__club"

    session = models.ForeignKey(PlaySession, on_delete=models.CASCADE, related_name="rsvp_awards")
    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.CASCADE,
        related_name="session_rsvp_awards",
    )
    points = models.PositiveSmallIntegerField(default=0, db_default=0)
    held_points = models.PositiveSmallIntegerField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True, db_default=models.functions.Now())

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["session", "character"], name="unique_session_character_rsvp_award"
            ),
        ]

    def __str__(self):
        return f"RSVP award for {self.character} @ {self.session}"


class SessionSettings(models.Model):
    """Per-club settings for play sessions."""

    club_path = "club"

    club = models.OneToOneField(
        "accounts.Club", on_delete=models.CASCADE, related_name="session_settings"
    )
    # Existing clubs without a settings row still default to zero.
    award_points = models.PositiveSmallIntegerField(default=0)
    rsvp_points = models.PositiveSmallIntegerField(
        "Points for answering an RSVP",
        default=DEFAULT_RSVP_POINTS,
        db_default=DEFAULT_RSVP_POINTS,
        validators=[MaxValueValidator(10)],
    )
    new_character_points = models.PositiveSmallIntegerField(
        "Downtime points for a new character",
        default=DEFAULT_NEW_CHARACTER_POINTS,
        db_default=DEFAULT_NEW_CHARACTER_POINTS,
        validators=[MaxValueValidator(10)],
    )
    appearance_bonus_points = models.PositiveSmallIntegerField(
        "Downtime points for describing appearance",
        default=DEFAULT_APPEARANCE_BONUS_POINTS,
        db_default=DEFAULT_APPEARANCE_BONUS_POINTS,
        validators=[MaxValueValidator(5)],
    )
    personality_bonus_points = models.PositiveSmallIntegerField(
        "Downtime points for personality, ideals, bonds and flaws",
        default=DEFAULT_PERSONALITY_BONUS_POINTS,
        db_default=DEFAULT_PERSONALITY_BONUS_POINTS,
        validators=[MaxValueValidator(5)],
    )
    default_location = models.CharField("Default session location", max_length=200, blank=True)
    feed_token = models.CharField(max_length=64, blank=True)

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["feed_token"],
                condition=~Q(feed_token=""),
                name="unique_session_feed_token",
            ),
        ]

    def __str__(self):
        return f"Session settings for {self.club}"


class Rumour(models.Model):
    """A one-line hook a GM posts for players between sessions."""

    club_path = "club"

    club = models.ForeignKey("accounts.Club", on_delete=models.CASCADE, related_name="rumours")
    text = models.CharField(max_length=140)
    location = models.ForeignKey(
        "map.Location",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rumours",
    )
    quest = models.ForeignKey(
        "quests.Quest",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rumours",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_rumours",
    )
    created = models.DateTimeField(auto_now_add=True)
    closed = models.BooleanField(default=False, db_default=False)
    is_starter = models.BooleanField(default=False, db_default=False)

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created", "-pk"]
        verbose_name = "rumor"
        verbose_name_plural = "rumors"

    def __str__(self):
        return self.text

    def clean(self):
        super().clean()
        errors = {}
        if self.club_id and self.location_id and self.location.tile.map.club_id != self.club_id:
            errors["location"] = "This location is not on one of the club's maps."
        if self.club_id and self.quest_id and self.quest.club_id != self.club_id:
            errors["quest"] = "This quest is not in the club."
        if errors:
            raise ValidationError(errors)


class RumourInterest(models.Model):
    """A member marks a rumour they want to chase. One row per (rumour, membership)."""

    club_path = "rumour__club"

    rumour = models.ForeignKey(Rumour, on_delete=models.CASCADE, related_name="interests")
    membership = models.ForeignKey(
        "accounts.Membership", on_delete=models.CASCADE, related_name="rumour_interests"
    )
    created = models.DateTimeField(auto_now_add=True)

    objects = ClubScopedManager()

    class Meta:
        verbose_name = "rumor interest"
        verbose_name_plural = "rumor interests"
        constraints = [
            models.UniqueConstraint(fields=["rumour", "membership"], name="unique_rumour_interest"),
        ]

    def __str__(self):
        return f"{self.membership} wants {self.rumour}"


# New models for wrap-up functionality
class SessionWrapup(models.Model):
    """A single wrap-up record for a play session."""

    club_path = "session__club"

    session = models.ForeignKey(
        PlaySession,
        on_delete=models.PROTECT,
        related_name="wrapups",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True)
    undone_at = models.DateTimeField(null=True, blank=True)
    undone_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    visited_tiles = models.JSONField(default=list, blank=True, db_default=[])
    credited_locations = models.JSONField(default=list, blank=True, db_default=[])
    ledger_entries = models.ManyToManyField(
        "ledger.LedgerEntry",
        blank=True,
        related_name="+",
    )
    point_entries = models.ManyToManyField(
        "downtime.DowntimePointEntry",
        blank=True,
        related_name="+",
    )

    table = models.ForeignKey(
        "SessionTable",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="wrapups",
    )

    class Meta:
        ordering = ["-created", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["table"],
                condition=Q(undone_at__isnull=True, table__isnull=False),
                name="one_active_wrapup_per_table",
            ),
            models.UniqueConstraint(
                fields=["session"],
                condition=Q(undone_at__isnull=True, table__isnull=True),
                name="one_active_untabled_wrapup_per_session",
            ),
        ]

    def __str__(self):
        return f"Wrap-up for {self.session}"

    @property
    def is_active(self):
        return self.undone_at is None


class WrapupXP(models.Model):
    """XP award for a character for a given wrap-up."""

    club_path = "wrapup__session__club"

    wrapup = models.ForeignKey(
        SessionWrapup,
        on_delete=models.CASCADE,
        related_name="xp_awards",
    )
    character = models.ForeignKey(
        "player_characters.Character",
        on_delete=models.PROTECT,
        related_name="+",
    )
    amount = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["wrapup", "character"],
                name="unique_wrapup_character_xp",
            ),
        ]

    def __str__(self):
        return f"{self.character} gets {self.amount} XP from {self.wrapup}"


class SessionTable(models.Model):
    """One game at a session, run by one GM."""

    club_path = "session__club"

    session = models.ForeignKey(PlaySession, on_delete=models.CASCADE, related_name="tables")
    name = models.CharField(max_length=100, blank=True, default="", db_default="")
    gm = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="session_tables",
    )
    gm_is_guest = models.BooleanField(default=False, db_default=False)
    is_default = models.BooleanField(default=False, db_default=False)
    recap = models.TextField(blank=True, default="", db_default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="session_tables_created",
    )
    created = models.DateTimeField(auto_now_add=True, db_default=models.functions.Now())

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-is_default", "created", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["session"],
                condition=Q(is_default=True),
                name="one_default_table_per_session",
            ),
            models.UniqueConstraint(
                fields=["session", "gm"],
                condition=Q(gm__isnull=False),
                name="one_table_per_gm_per_session",
            ),
        ]

    def __str__(self):
        return self.label

    @property
    def label(self):
        if self.name:
            return self.name
        if self.is_default:
            return "Club table"
        if self.gm_id:
            return f"{person_name(self.gm)}'s table"
        return "Table"


class TableUpdate(models.Model):
    """A table update proposed by an agent or a guest GM, held for a GM to apply."""

    class Source(models.TextChoices):
        AGENT = "agent", "Agent"
        GUEST = "guest", "Guest GM"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPLIED = "applied", "Applied"
        RETURNED = "returned", "Returned"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    club_path = "table__session__club"

    table = models.ForeignKey(SessionTable, on_delete=models.CASCADE, related_name="updates")
    source = models.CharField(
        max_length=10, choices=Source.choices, default=Source.AGENT, db_default=Source.AGENT
    )
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="table_updates_proposed",
    )
    connection = models.ForeignKey(
        "agent_access.AgentConnection",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="table_updates",
    )
    idempotency_key = models.CharField(max_length=200, blank=True, default="", db_default="")
    payload = models.JSONField(default=dict, db_default={})
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
        db_default=Status.PENDING,
    )
    note = models.TextField(blank=True, default="", db_default="")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="table_updates_decided",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    wrapup = models.ForeignKey(
        SessionWrapup,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="table_updates",
    )
    created = models.DateTimeField(auto_now_add=True, db_default=models.functions.Now())

    objects = ClubScopedManager()

    class Meta:
        ordering = ["-created", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "idempotency_key"],
                condition=~Q(idempotency_key=""),
                name="unique_table_update_idempotency",
            ),
            models.UniqueConstraint(
                fields=["table"],
                condition=Q(status="pending"),
                name="one_pending_update_per_table",
            ),
        ]

    def __str__(self):
        return f"Update for {self.table} ({self.status})"


class SessionGuestGM(models.Model):
    """A club member named as a guest GM for one session."""

    club_path = "session__club"

    session = models.ForeignKey(PlaySession, on_delete=models.CASCADE, related_name="guest_gms")
    membership = models.ForeignKey(
        "accounts.Membership", on_delete=models.CASCADE, related_name="+"
    )
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created = models.DateTimeField(auto_now_add=True, db_default=models.functions.Now())

    objects = ClubScopedManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["session", "membership"], name="one_guest_gm_per_member_per_session"
            ),
        ]

    def __str__(self):
        return f"{self.membership} guest GM for {self.session}"
