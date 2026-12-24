from django.contrib import admin

from core.admin_club import club_column

from .models import (
    OutsideRewardsDismissal,
    RewardGrant,
    RewardMark,
    RewardRequest,
    RewardRequestLine,
    SelfXP,
)


class RewardRequestLineInline(admin.TabularInline):
    model = RewardRequestLine
    extra = 0
    raw_id_fields = ["item"]


@admin.register(RewardRequest)
class RewardRequestAdmin(admin.ModelAdmin):
    list_display = ["id", "character", "session", "club", "created"]
    list_filter = ["club"]
    search_fields = ["character__name", "source"]
    list_select_related = ["character", "session", "club"]
    raw_id_fields = ["club", "message", "character", "session", "decided_by", "wrapup"]
    readonly_fields = ["created"]
    inlines = [RewardRequestLineInline]


@admin.register(RewardRequestLine)
class RewardRequestLineAdmin(admin.ModelAdmin):
    list_display = ["id", "request", "item", "text", "quantity", "row_club"]
    row_club = club_column("request__club")
    list_filter = ["request__club"]
    list_select_related = ["request__club", "item"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["request", "item"]


@admin.register(RewardGrant)
class RewardGrantAdmin(admin.ModelAdmin):
    list_display = ["id", "request", "character", "xp", "created", "undone_at", "row_club"]
    row_club = club_column("request__club")
    list_filter = ["request__club"]
    search_fields = ["character__name"]
    list_select_related = ["character", "request__club"]
    raw_id_fields = [
        "request",
        "character",
        "session",
        "created_by",
        "undone_by",
        "ledger_entries",
        "point_entries",
    ]
    readonly_fields = ["created", "row_club"]


@admin.register(RewardMark)
class RewardMarkAdmin(admin.ModelAdmin):
    list_display = ["character", "session", "reward", "created", "row_club"]
    row_club = club_column("character__club")
    list_filter = ["reward", "character__club"]
    search_fields = ["character__name"]
    list_select_related = ["character__club", "session"]
    raw_id_fields = ["character", "session", "created_by"]
    readonly_fields = ["created", "row_club"]


@admin.register(OutsideRewardsDismissal)
class OutsideRewardsDismissalAdmin(admin.ModelAdmin):
    list_display = ["character", "dismissed_by", "dismissed_at", "row_club"]
    row_club = club_column("character__club")
    list_filter = ["character__club"]
    search_fields = ["character__name"]
    list_select_related = ["character__club"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "dismissed_by"]


@admin.register(SelfXP)
class SelfXPAdmin(admin.ModelAdmin):
    list_display = ["character", "session", "kind", "amount", "created", "row_club"]
    row_club = club_column("character__club")
    list_filter = ["character__club"]
    search_fields = ["character__name"]
    list_select_related = ["character__club", "session"]
    raw_id_fields = ["character", "session", "added_by"]
    readonly_fields = [
        "character",
        "session",
        "kind",
        "amount",
        "added_by",
        "note",
        "created",
        "row_club",
    ]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
