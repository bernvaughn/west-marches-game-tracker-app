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
    autocomplete_fields = ["character", "confirmed_by"]
    readonly_fields = ["confirmed_at"]


class SessionAwardInline(admin.TabularInline):
    model = SessionAward
    extra = 0
    show_change_link = True
    autocomplete_fields = ["character"]


@admin.register(SessionWrapup)
class SessionWrapupAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "created_by", "created", "undone_at", "undone_by"]
    list_filter = ["session__club"]
    search_fields = ["session__title"]
    list_select_related = ["session", "created_by", "undone_by"]
    ordering = ["-created"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields] + ["ledger_entries", "point_entries"]

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WrapupXP)
class WrapupXPAdmin(admin.ModelAdmin):
    list_display = ["id", "wrapup", "character", "amount"]
    list_filter = ["wrapup__session__club"]
    search_fields = ["character__name"]
    list_select_related = ["wrapup", "character"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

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


@admin.register(SessionRsvpAward)
class SessionRsvpAwardAdmin(SessionAwardAdmin):
    list_display = [*SessionAwardAdmin.list_display, "held_points"]
    readonly_fields = ["session", "character", "points", "held_points", "created"]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SessionSettings)
class SessionSettingsAdmin(admin.ModelAdmin):
    list_display = ["club", "award_points", "rsvp_points", "feed_token"]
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
    list_display = ["id", "rumour", "membership", "created"]
    list_filter = ["rumour__club"]
    search_fields = ["rumour__text", "membership__user__email"]
    autocomplete_fields = ["rumour", "membership"]
    readonly_fields = ["created"]


@admin.register(SessionTable)
class SessionTableAdmin(admin.ModelAdmin):
    list_display = ["id", "session", "name", "gm", "gm_is_guest", "is_default"]
    list_filter = ["session__club", "is_default", "gm_is_guest"]
    search_fields = ["session__title", "name"]
    list_select_related = ["session", "gm"]
    autocomplete_fields = ["gm", "created_by"]


@admin.register(TableUpdate)
class TableUpdateAdmin(admin.ModelAdmin):
    list_display = ["id", "table", "source", "status", "proposed_by", "created"]
    list_filter = ["table__session__club", "source", "status"]
    list_select_related = ["table", "proposed_by"]
    ordering = ["-created"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
