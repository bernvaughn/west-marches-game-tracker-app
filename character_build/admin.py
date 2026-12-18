"""Admin registration for character build state."""

from django.contrib import admin

from .models import (
    CharacterChoice,
    CharacterChoiceChange,
    DeferredChoice,
    NumberAdjustment,
    NumberAdjustmentChange,
    ProficiencyMark,
)


@admin.register(CharacterChoice)
class CharacterChoiceAdmin(admin.ModelAdmin):
    list_display = ["character", "feature", "slot", "chosen_at"]
    list_filter = ["chosen_at"]
    search_fields = ["character__name", "feature__name"]
    raw_id_fields = ["character", "feature", "feat", "option", "subclass", "chosen_by"]
    list_select_related = ["character", "feature"]


@admin.register(CharacterChoiceChange)
class CharacterChoiceChangeAdmin(admin.ModelAdmin):
    list_display = ["character", "feature", "slot", "action", "by", "at"]
    list_filter = ["action", "at"]
    search_fields = ["character__name", "feature__name"]
    readonly_fields = [
        "character",
        "feature",
        "slot",
        "action",
        "old_value",
        "new_value",
        "note",
        "by",
        "at",
    ]
    date_hierarchy = "at"
    ordering = ["-at"]
    list_select_related = ["character", "feature", "by"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ProficiencyMark)
class ProficiencyMarkAdmin(admin.ModelAdmin):
    list_display = ["character", "kind", "key", "level", "at"]
    list_filter = ["kind", "level"]
    search_fields = ["character__name", "key"]
    raw_id_fields = ["character", "by"]
    list_select_related = ["character"]


@admin.register(DeferredChoice)
class DeferredChoiceAdmin(admin.ModelAdmin):
    list_display = ["character", "feature", "slot", "at"]
    search_fields = ["character__name", "feature__name"]
    raw_id_fields = ["character", "feature", "by"]
    list_select_related = ["character", "feature"]


@admin.register(NumberAdjustment)
class NumberAdjustmentAdmin(admin.ModelAdmin):
    list_display = ["character", "target", "key", "amount", "at"]
    list_filter = ["target"]
    search_fields = ["character__name", "note"]
    raw_id_fields = ["character", "by"]
    list_select_related = ["character"]


@admin.register(NumberAdjustmentChange)
class NumberAdjustmentChangeAdmin(admin.ModelAdmin):
    list_display = ["character", "target", "key", "action", "old_amount", "new_amount", "at"]
    list_filter = ["action", "target", "at"]
    search_fields = ["character__name", "note"]
    readonly_fields = [
        "character",
        "target",
        "key",
        "action",
        "old_amount",
        "new_amount",
        "note",
        "by",
        "at",
    ]
    date_hierarchy = "at"
    ordering = ["-at"]
    list_select_related = ["character", "by"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
