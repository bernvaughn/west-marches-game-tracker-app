"""Admin registration for character build state."""

from django.contrib import admin

from core.admin_club import club_column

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
    row_club = club_column("character__club")
    list_display = ["character", "feature", "slot", "chosen_at", "row_club"]
    list_filter = ["chosen_at", "character__club"]
    search_fields = ["character__name", "feature__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = [
        "character",
        "feature",
        "feat",
        "option",
        "subclass",
        "chosen_by",
        "weapon",
    ]
    list_select_related = ["character", "feature", "character__club"]


@admin.register(CharacterChoiceChange)
class CharacterChoiceChangeAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "feature", "slot", "action", "by", "at", "row_club"]
    list_filter = ["action", "at", "character__club"]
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
        "row_club",
    ]
    date_hierarchy = "at"
    ordering = ["-at"]
    list_select_related = ["character", "feature", "by", "character__club"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ProficiencyMark)
class ProficiencyMarkAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "kind", "key", "level", "at", "row_club"]
    list_filter = ["kind", "level", "character__club"]
    search_fields = ["character__name", "key"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "by"]
    list_select_related = ["character", "character__club"]


@admin.register(DeferredChoice)
class DeferredChoiceAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "feature", "slot", "at", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "feature__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "feature", "by"]
    list_select_related = ["character", "feature", "character__club"]


@admin.register(NumberAdjustment)
class NumberAdjustmentAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "target", "key", "amount", "at", "row_club"]
    list_filter = ["target", "character__club"]
    search_fields = ["character__name", "note"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "by"]
    list_select_related = ["character", "character__club"]


@admin.register(NumberAdjustmentChange)
class NumberAdjustmentChangeAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = [
        "character",
        "target",
        "key",
        "action",
        "old_amount",
        "new_amount",
        "at",
        "row_club",
    ]
    list_filter = ["action", "target", "at", "character__club"]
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
        "row_club",
    ]
    date_hierarchy = "at"
    ordering = ["-at"]
    list_select_related = ["character", "by", "character__club"]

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
    row_club = club_column("character__club")
    list_display = ["character", "formula", "totals", "by", "at", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name"]
    readonly_fields = ["row_club"]
    date_hierarchy = "at"
    list_select_related = ["character", "by", "character__club"]


@admin.register(NewCharacterRoll)
class NewCharacterRollAdmin(_ReadOnlyAdmin):
    row_club = club_column("membership__club")
    list_display = ["membership", "formula", "totals", "character", "at", "row_club"]
    readonly_fields = ["row_club"]
    list_filter = ["membership__club"]
    list_select_related = ["membership", "character", "membership__club"]


@admin.register(AbilityScoreChange)
class AbilityScoreChangeAdmin(_ReadOnlyAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "action", "old_method", "new_method", "by", "at", "row_club"]
    list_filter = ["action", "character__club"]
    search_fields = ["character__name"]
    readonly_fields = ["row_club"]
    date_hierarchy = "at"
    list_select_related = ["character", "by", "character__club"]


@admin.register(ClubAbilityRules)
class ClubAbilityRulesAdmin(admin.ModelAdmin):
    list_display = ["club", "roll_formula", "point_buy_budget"]
    search_fields = ["club__name"]
    list_filter = ["club"]
    raw_id_fields = ["club"]


@admin.register(HitPointLevel)
class HitPointLevelAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = [
        "character",
        "character_class",
        "class_level",
        "method",
        "value",
        "at",
        "row_club",
    ]
    list_filter = ["method", "character__club"]
    search_fields = ["character__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "character_class", "by"]
    list_select_related = ["character", "character_class", "character__club"]


@admin.register(HitPointRule)
class HitPointRuleAdmin(admin.ModelAdmin):
    list_display = ["club", "method"]
    search_fields = ["club__name"]
    list_filter = ["club"]
    raw_id_fields = ["club"]


@admin.register(HitPointChange)
class HitPointChangeAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "class_name", "class_level", "action", "by", "at", "row_club"]
    list_filter = ["action", "at", "character__club"]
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
        "row_club",
    ]
    date_hierarchy = "at"
    ordering = ["-at"]
    list_select_related = ["character", "by", "character__club"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
