from django.contrib import admin

from core.admin_club import club_column
from ledger.admin import ReadOnlyAdmin

from .models import ClubGoal, GoalGift, GoalGiftItem, GoalItemNeed, GoalReward


class GoalItemNeedInline(admin.TabularInline):
    model = GoalItemNeed
    extra = 0
    autocomplete_fields = ["item"]


@admin.register(ClubGoal)
class ClubGoalAdmin(admin.ModelAdmin):
    list_display = ("name", "club", "status", "street_position")
    list_filter = ("club", "status")
    search_fields = ("name",)
    inlines = [GoalItemNeedInline]
    autocomplete_fields = ["club", "created_by"]


@admin.register(GoalItemNeed)
class GoalItemNeedAdmin(admin.ModelAdmin):
    list_display = ("goal", "item", "quantity", "row_club")
    row_club = club_column("goal__club")
    list_filter = ("goal__club",)
    list_select_related = ("goal__club", "item")
    readonly_fields = ("row_club",)
    autocomplete_fields = ["goal", "item"]


@admin.register(GoalReward)
class GoalRewardAdmin(admin.ModelAdmin):
    list_display = ("goal", "kind", "opened_at", "row_club")
    row_club = club_column("goal__club")
    list_filter = ("goal__club",)
    list_select_related = ("goal__club",)
    readonly_fields = ("row_club",)
    autocomplete_fields = [
        "goal",
        "shop",
        "quest",
        "downtime_action",
        "location",
        "planned_by",
        "opened_by",
    ]


@admin.register(GoalGift)
class GoalGiftAdmin(ReadOnlyAdmin):
    list_display = ("goal", "character", "coins", "points", "created", "row_club")
    row_club = club_column("goal__club")
    list_filter = ("goal__club",)
    list_select_related = ("goal__club", "character")
    readonly_fields = ("row_club",)


@admin.register(GoalGiftItem)
class GoalGiftItemAdmin(ReadOnlyAdmin):
    list_display = ("gift", "item", "quantity", "row_club")
    row_club = club_column("gift__goal__club")
    list_filter = ("gift__goal__club",)
    list_select_related = ("gift__goal__club", "item")
    readonly_fields = ("row_club",)
