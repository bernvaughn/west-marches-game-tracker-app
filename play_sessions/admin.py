from django.contrib import admin

from .models import (
    AttendanceChange,
    AttendanceHint,
    PlayerRSVP,
    PlaySession,
    Rumour,
    RumourInterest,
    SessionAttendance,
    SessionAward,
    SessionSettings,
    SessionWrapup,
    WrapupXP,
)


class SessionWrapupAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "created_by", "created", "undone_at", "undone_by"]
    list_filter = ["session__club"]
    search_fields = ["session__title"]
    readonly_fields = ["created", "undone_at", "undone_by"]
    readonly_fields = ["created", "undone_at", "undone_by"]
    inlines = []


class WrapupXPAdmin(admin.ModelAdmin):
    list_display = ["id", "wrapup", "character", "amount"]
    list_filter = ["wrapup__session__club"]
    search_fields = ["character__name"]
    readonly_fields = ["created"]
    inlines = []


@admin.register(PlaySession)
class PlaySessionAdmin(admin.ModelAdmin):
    list_display = ["id", "club", "title", "starts_at", "cancelled"]
    list_filter = ["cancelled", "club"]
    search_fields = ["title", "club__name", "location"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    readonly_fields = ["created", "updated"]
    inlines = [PlayerRSVPInline, SessionAttendanceInline, SessionAwardInline, SessionWrapupInline]


@admin.register(PlayerRSVP)
class PlayerRSVPAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "member", "answer", "answered_by", "answered_at"]
    list_filter = ["answer", "session__club"]
    search_fields = ["session__title", "member__user__email"]
    autocomplete_fields = ["session", "member", "answered_by"]
    list_select_related = ["session", "member__user", "answered_by"]
    readonly_fields = ["answered_at"]
    date_hierarchy = "answered_at"
    ordering = ["-answered_at"]


@admin.register(AttendanceHint)
class AttendanceHintAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "character", "created"]
    list_filter = ["session__club"]
    search_fields = ["session__title", "character__name"]
    autocomplete_fields = ["session", "character"]
    list_select_related = ["session", "character"]
    readonly_fields = ["created"]
    date_hierarchy = "created"
    ordering = ["-created"]


@admin.register(SessionAttendance)
class SessionAttendanceAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "character", "played", "confirmed_by", "confirmed_at"]
    list_filter = ["played", "session__club"]
    search_fields = ["session__title", "character__name"]
    autocomplete_fields = ["session", "character", "confirmed_by"]
    list_select_related = ["session", "character", "confirmed_by"]
    readonly_fields = ["confirmed_at"]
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
    ]
    list_filter = ["session__club"]
    search_fields = ["session__title", "character__name"]
    readonly_fields = [
        "session",
        "character",
        "old_played",
        "new_played",
        "changed_by",
        "changed_at",
    ]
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
    list_display = ["id", "session", "character", "points"]
    list_filter = ["session__club"]
    search_fields = ["session__title", "character__name"]
    autocomplete_fields = ["session", "character"]
    list_select_related = ["session", "character"]
    ordering = ["-session__starts_at"]


@admin.register(SessionSettings)
class SessionSettingsAdmin(admin.ModelAdmin):
    list_display = ["club", "award_points", "feed_token"]
    search_fields = ["club__name"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    ordering = ["club__name"]