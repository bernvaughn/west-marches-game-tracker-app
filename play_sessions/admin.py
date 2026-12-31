from django.contrib import admin

from core.admin_club import club_column

from .models import (
    AttendanceChange,
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    Rumour,
    RumourInterest,
    SessionAttendance,
    SessionAward,
    SessionGuestGM,
    SessionRsvpAward,
    SessionSettings,
    SessionTable,
    SessionWrapup,
    TableUpdate,
    WrapupXP,
)


class PlayerRSVPInline(admin.TabularInline):
    model = PlayerRSVP
    extra = 0
    show_change_link = True
    autocomplete_fields = ["member", "answered_by"]
    readonly_fields = ["answered_at"]


class SessionAttendanceInline(admin.TabularInline):
    model = SessionAttendance
    extra = 0
    show_change_link = True
    autocomplete_fields = ["character", "confirmed_by", "table"]
    readonly_fields = ["confirmed_at"]


class SessionAwardInline(admin.TabularInline):
    model = SessionAward
    extra = 0
    show_change_link = True
    autocomplete_fields = ["character"]


@admin.register(SessionWrapup)
class SessionWrapupAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "created_by", "created", "undone_at", "undone_by", "row_club"]
    row_club = club_column("session__club")
    list_filter = ["session__club"]
    search_fields = ["session__title"]
    list_select_related = ["session__club", "created_by", "undone_by"]
    ordering = ["-created"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields] + [
            "ledger_entries",
            "point_entries",
            "row_club",
        ]

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WrapupXP)
class WrapupXPAdmin(admin.ModelAdmin):
    list_display = ["id", "wrapup", "character", "amount", "row_club"]
    row_club = club_column("wrapup__session__club")
    list_filter = ["wrapup__session__club"]
    search_fields = ["character__name"]
    list_select_related = ["wrapup__session__club", "character"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields] + ["row_club"]

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PlaySession)
class PlaySessionAdmin(admin.ModelAdmin):
    list_display = ["id", "club", "title", "starts_at", "cancelled"]
    list_filter = ["cancelled", "club"]
    search_fields = ["title", "club__name", "location"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    readonly_fields = ["created", "updated"]
    inlines = [PlayerRSVPInline, SessionAttendanceInline, SessionAwardInline]
    date_hierarchy = "starts_at"
    ordering = ["-starts_at"]
    fieldsets = (
        ("Main", {"fields": ("club", "title", "cancelled")}),
        ("Schedule", {"fields": ("starts_at", "ends_at", "location", "created", "updated")}),
        ("Notes", {"fields": ("notes", "recap", "gm_notes"), "classes": ("collapse",)}),
    )


@admin.register(PlayerRSVP)
class PlayerRSVPAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "member", "answer", "answered_by", "answered_at", "row_club"]
    row_club = club_column("session__club")
    list_filter = ["answer", "session__club"]
    search_fields = ["session__title", "member__user__email"]
    autocomplete_fields = ["session", "member", "answered_by"]
    list_select_related = ["session__club", "member__user", "answered_by"]
    readonly_fields = ["answered_at", "row_club"]
    date_hierarchy = "answered_at"
    ordering = ["-answered_at"]


@admin.register(AttendanceHint)
class AttendanceHintAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "character", "created", "row_club"]
    row_club = club_column("session__club")
    list_filter = ["session__club"]
    search_fields = ["session__title", "character__name"]
    autocomplete_fields = ["session", "character"]
    list_select_related = ["session__club", "character"]
    readonly_fields = ["created", "row_club"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(SessionAttendance)
class SessionAttendanceAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "session",
        "character",
        "played",
        "confirmed_by",
        "confirmed_at",
        "row_club",
    ]
    row_club = club_column("session__club")
    list_filter = ["played", "session__club"]
    search_fields = ["session__title", "character__name"]
    autocomplete_fields = ["session", "character", "confirmed_by", "table"]
    list_select_related = ["session__club", "character", "confirmed_by"]
    readonly_fields = ["confirmed_at", "row_club"]
    date_hierarchy = "confirmed_at"
    ordering = ["-confirmed_at"]


@admin.register(AttendanceChange)
class AttendanceChangeAdmin(admin.ModelAdmin):
    list_display = [
        "id",
        "session",
        "character",
        "old_played",
        "new_played",
        "changed_by",
        "changed_at",
        "row_club",
    ]
    row_club = club_column("session__club")
    list_filter = ["session__club"]
    search_fields = ["session__title", "character__name"]
    readonly_fields = [
        "session",
        "character",
        "old_played",
        "new_played",
        "changed_by",
        "changed_at",
        "row_club",
    ]
    list_select_related = ["session__club", "character", "changed_by"]
    date_hierarchy = "changed_at"
    ordering = ["-changed_at"]

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SessionAward)
class SessionAwardAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "character", "points", "row_club"]
    row_club = club_column("session__club")
    list_filter = ["session__club"]
    search_fields = ["session__title", "character__name"]
    autocomplete_fields = ["session", "character"]
    list_select_related = ["session__club", "character"]
    readonly_fields = ["row_club"]
    ordering = ["-session__starts_at"]


@admin.register(SessionRsvpAward)
class SessionRsvpAwardAdmin(SessionAwardAdmin):
    list_display = [*SessionAwardAdmin.list_display, "held_points"]
    readonly_fields = ["session", "character", "points", "held_points", "created", "row_club"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SessionSettings)
class SessionSettingsAdmin(admin.ModelAdmin):
    list_display = ["club", "award_points", "rsvp_points", "feed_token"]
    list_filter = ["club"]
    search_fields = ["club__name"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    ordering = ["club__name"]


class RumourInterestInline(admin.TabularInline):
    model = RumourInterest
    extra = 0
    autocomplete_fields = ["membership"]
    readonly_fields = ["created"]


@admin.register(Rumour)
class RumourAdmin(admin.ModelAdmin):
    list_display = ["id", "club", "text", "location", "quest", "closed", "created"]
    list_filter = ["closed", "club"]
    search_fields = ["text", "club__name"]
    autocomplete_fields = ["club", "location", "quest", "created_by"]
    list_select_related = ["club", "location", "quest"]
    readonly_fields = ["created"]
    ordering = ["-created"]
    inlines = [RumourInterestInline]


@admin.register(RumourInterest)
class RumourInterestAdmin(admin.ModelAdmin):
    list_display = ["id", "rumour", "membership", "created", "row_club"]
    row_club = club_column("rumour__club")
    list_filter = ["rumour__club"]
    search_fields = ["rumour__text", "membership__user__email"]
    autocomplete_fields = ["rumour", "membership"]
    list_select_related = ["rumour__club", "membership__user"]
    readonly_fields = ["created", "row_club"]


@admin.register(SessionTable)
class SessionTableAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "name", "gm", "gm_is_guest", "is_default", "row_club"]
    row_club = club_column("session__club")
    list_filter = ["session__club", "is_default", "gm_is_guest"]
    search_fields = ["session__title", "name"]
    list_select_related = ["session__club", "gm"]
    readonly_fields = ["row_club"]
    autocomplete_fields = ["session", "gm", "created_by"]


@admin.register(SessionGuestGM)
class SessionGuestGMAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "membership", "added_by", "created", "row_club"]
    row_club = club_column("session__club")
    list_filter = ["session__club"]
    search_fields = ["session__title"]
    list_select_related = ["session__club", "membership__user", "added_by"]
    readonly_fields = ["row_club"]
    autocomplete_fields = ["session", "membership", "added_by"]


@admin.register(TableUpdate)
class TableUpdateAdmin(admin.ModelAdmin):
    list_display = ["id", "table", "source", "status", "proposed_by", "created", "row_club"]
    row_club = club_column("table__session__club")
    list_filter = ["table__session__club", "source", "status"]
    list_select_related = ["table__session__club", "proposed_by"]
    ordering = ["-created"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields] + ["row_club"]

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
