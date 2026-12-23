from django.contrib import admin

from core.admin_club import club_column

from .models import Quest, QuestCompletion, QuestRequirement, QuestReward


class RequirementInline(admin.TabularInline):
    model = QuestRequirement
    extra = 0
    show_change_link = True
    autocomplete_fields = ["item"]


class RewardInline(admin.TabularInline):
    model = QuestReward
    extra = 0
    show_change_link = True
    autocomplete_fields = ["item"]


@admin.register(Quest)
class QuestAdmin(admin.ModelAdmin):
    list_display = ("name", "club", "start_date", "end_date")
    inlines = [RequirementInline, RewardInline]
    list_filter = ["club"]
    search_fields = ["name"]
    date_hierarchy = "start_date"
    ordering = ["name"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]


@admin.register(QuestRequirement)
class QuestRequirementAdmin(admin.ModelAdmin):
    row_club = club_column("quest__club")
    list_display = ["quest", "item", "quantity", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["quest__club", "quest", "item"]
    list_filter = ["quest__club"]
    search_fields = ["quest__name", "item__name"]
    ordering = ["quest", "item"]
    autocomplete_fields = ["quest", "item"]


@admin.register(QuestReward)
class QuestRewardAdmin(admin.ModelAdmin):
    row_club = club_column("quest__club")
    list_display = ["quest", "item", "quantity", "coins", "downtime_points", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["quest__club", "quest", "item"]
    list_filter = ["quest__club"]
    search_fields = ["quest__name", "item__name"]
    ordering = ["quest"]
    autocomplete_fields = ["quest", "item"]


@admin.register(QuestCompletion)
class QuestCompletionAdmin(admin.ModelAdmin):
    row_club = club_column("quest__club")
    list_display = ["character", "quest", "date", "created", "row_club"]
    list_filter = ["quest__club"]
    search_fields = ["character__name", "quest__name"]
    date_hierarchy = "date"
    ordering = ["-date"]
    autocomplete_fields = ["quest", "character"]
    readonly_fields = ["created", "row_club"]
    list_select_related = ["character", "quest", "quest__club"]
