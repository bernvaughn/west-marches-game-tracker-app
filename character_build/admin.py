"""Admin registration for character build state."""

from django.contrib import admin

from .models import (
    AbilityRoll,
    AbilityScoreChange,
    CharacterChoice,
    CharacterChoiceChange,
    ClubAbilityRules,
    DeferredChoice,
    HitPointChange,
    HitPointLevel,
    HitPointRule,
    NewCharacterRoll,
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


class _ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AbilityRoll)
class AbilityRollAdmin(_ReadOnlyAdmin):
    list_display = ["character", "formula", "totals", "by", "at"]
    search_fields = ["character__name"]
    date_hierarchy = "at"
    list_select_related = ["character", "by"]


@admin.register(NewCharacterRoll)
class NewCharacterRollAdmin(_ReadOnlyAdmin):
    list_display = ["membership", "formula", "totals", "character", "at"]
    list_select_related = ["membership", "character"]


@admin.register(AbilityScoreChange)
class AbilityScoreChangeAdmin(_ReadOnlyAdmin):
    list_display = ["character", "action", "old_method", "new_method", "by", "at"]
    list_filter = ["action"]
    search_fields = ["character__name"]
    date_hierarchy = "at"
    list_select_related = ["character", "by"]


@admin.register(ClubAbilityRules)
class ClubAbilityRulesAdmin(admin.ModelAdmin):
    list_display = ["club", "roll_formula", "point_buy_budget"]
    raw_id_fields = ["club"]


@admin.register(HitPointLevel)
class HitPointLevelAdmin(admin.ModelAdmin):
    list_display = ["character", "character_class", "class_level", "method", "value", "at"]
    list_filter = ["method"]
    search_fields = ["character__name"]
    raw_id_fields = ["character", "character_class", "by"]
    list_select_related = ["character", "character_class"]


@admin.register(HitPointRule)
class HitPointRuleAdmin(admin.ModelAdmin):
    list_display = ["club", "method"]
    raw_id_fields = ["club"]


@admin.register(HitPointChange)
class HitPointChangeAdmin(admin.ModelAdmin):
    list_display = ["character", "class_name", "class_level", "action", "by", "at"]
    list_filter = ["action", "at"]
    search_fields = ["character__name", "class_name"]
    readonly_fields = [
        "character",
        "character_class",
        "class_name",
        "class_level",
        "action",
        "old_method",
        "new_method",
        "old_value",
        "new_value",
        "old_max_hp",
        "new_max_hp",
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
