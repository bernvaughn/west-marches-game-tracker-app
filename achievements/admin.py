from django.contrib import admin

from core.admin_club import club_column

from .models import AchievementState, CharacterAchievement


@admin.register(CharacterAchievement)
class CharacterAchievementAdmin(admin.ModelAdmin):
    list_display = ["character", "key", "title", "earned_on", "backfilled", "club"]
    list_filter = ["backfilled", "club"]
    search_fields = ["character__name", "key", "title", "club__name"]
    list_select_related = ["character", "club"]
    raw_id_fields = ["character", "club", "given_by"]
    readonly_fields = ["created"]


@admin.register(AchievementState)
class AchievementStateAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "known_rules", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name"]
    readonly_fields = ["row_club"]
    list_select_related = ["character", "character__club"]
    raw_id_fields = ["character"]
