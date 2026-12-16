from django.contrib import admin

from ledger.admin import ReadOnlyAdmin

from .models import ClubGoal, GoalGift, GoalGiftItem, GoalItemNeed, GoalReward


class GoalItemNeedInline(admin.TabularInline):
    model = GoalItemNeed
    extra = 0


@admin.register(ClubGoal)
class ClubGoalAdmin(admin.ModelAdmin):
    list_display = ("name", "club", "status", "street_position")
    list_filter = ("club", "status")
    search_fields = ("name",)
    inlines = [GoalItemNeedInline]


@admin.register(GoalItemNeed)
class GoalItemNeedAdmin(admin.ModelAdmin):
    list_display = ("goal", "item", "quantity")


@admin.register(GoalReward)
class GoalRewardAdmin(admin.ModelAdmin):
    list_display = ("goal", "kind", "opened_at")


@admin.register(GoalGift)
class GoalGiftAdmin(ReadOnlyAdmin):
    list_display = ("goal", "character", "coins", "points", "created")


@admin.register(GoalGiftItem)
class GoalGiftItemAdmin(ReadOnlyAdmin):
    list_display = ("gift", "item", "quantity")
