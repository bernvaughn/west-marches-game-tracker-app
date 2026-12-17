from django.contrib import admin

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
    list_display = ["character", "known_rules"]
    search_fields = ["character__name"]
    list_select_related = ["character"]
    raw_id_fields = ["character"]
