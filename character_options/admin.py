"""Admin registration for character options."""

from django.contrib import admin

from core.admin_club import club_column

from .models import (
    Background,
    CharacterClass,
    CustomValueReview,
    Feat,
    FeatureOption,
    OptionFeature,
    Species,
    Subclass,
)


@admin.action(description="Activate selected", permissions=["change"])
def activate_selected(modeladmin, request, queryset):
    """Make the selected options active again."""
    count = queryset.update(is_active=True)
    modeladmin.message_user(request, f"Activated {count}.")


@admin.action(description="Deactivate selected", permissions=["change"])
def deactivate_selected(modeladmin, request, queryset):
    """Archive the selected options."""
    count = queryset.update(is_active=False)
    modeladmin.message_user(request, f"Deactivated {count}.")


@admin.register(Species)
class SpeciesAdmin(admin.ModelAdmin):
    """Playable species for a club."""

    actions = [activate_selected, deactivate_selected]
    list_display = ["name", "club", "is_active", "sort_order"]
    list_filter = ["club", "is_active"]
    search_fields = ["name"]
    ordering = ["sort_order", "name"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    date_hierarchy = "created"


@admin.register(CharacterClass)
class CharacterClassAdmin(admin.ModelAdmin):
    """Character classes for a club."""

    actions = [activate_selected, deactivate_selected]
    list_display = ["name", "club", "is_active", "sort_order"]
    list_filter = ["club", "is_active"]
    search_fields = ["name"]
    ordering = ["sort_order", "name"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    date_hierarchy = "created"


@admin.register(Background)
class BackgroundAdmin(admin.ModelAdmin):
    """Character backgrounds for a club."""

    actions = [activate_selected, deactivate_selected]
    list_display = ["name", "club", "is_active", "sort_order"]
    list_filter = ["club", "is_active"]
    search_fields = ["name"]
    ordering = ["sort_order", "name"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]
    date_hierarchy = "created"


@admin.register(Subclass)
class SubclassAdmin(admin.ModelAdmin):
    """Subclasses of a club's classes."""

    actions = [activate_selected, deactivate_selected]
    list_display = ["name", "character_class", "club", "is_active", "is_srd"]
    list_filter = ["club", "is_active", "is_srd"]
    search_fields = ["name"]
    ordering = ["character_class__name", "sort_order", "name"]
    autocomplete_fields = ["club", "character_class", "spell_list_class"]
    list_select_related = ["club", "character_class"]


@admin.register(Feat)
class FeatAdmin(admin.ModelAdmin):
    """Feats a club offers."""

    actions = [activate_selected, deactivate_selected]
    list_display = ["name", "category", "club", "is_active", "is_srd"]
    list_filter = ["club", "category", "is_active", "is_srd"]
    search_fields = ["name"]
    ordering = ["sort_order", "name"]
    autocomplete_fields = ["club"]
    list_select_related = ["club"]


@admin.register(OptionFeature)
class OptionFeatureAdmin(admin.ModelAdmin):
    """Features granted by species, classes, subclasses and backgrounds."""

    actions = [activate_selected, deactivate_selected]
    list_display = [
        "name",
        "is_active",
        "level",
        "species",
        "character_class",
        "subclass",
        "background",
        "club",
    ]
    list_filter = ["club", "is_active", "is_srd", "choice_kind"]
    search_fields = ["name"]
    ordering = ["level", "sort_order", "name"]
    autocomplete_fields = ["club"]
    raw_id_fields = ["species", "character_class", "subclass", "background"]
    list_select_related = ["club", "species", "character_class", "subclass", "background"]


@admin.register(FeatureOption)
class FeatureOptionAdmin(admin.ModelAdmin):
    """Options a player picks for a feature."""

    row_club = club_column("feature__club")

    actions = [activate_selected, deactivate_selected]
    list_display = ["name", "feature", "is_active", "sort_order", "row_club"]
    list_filter = ["is_active", "feature__club"]
    search_fields = ["name", "feature__name"]
    readonly_fields = ["row_club"]
    ordering = ["feature", "sort_order", "name"]
    raw_id_fields = ["feature"]
    list_select_related = ["feature", "feature__club"]


@admin.register(CustomValueReview)
class CustomValueReviewAdmin(admin.ModelAdmin):
    """Admin decisions about custom species, class and background values."""

    list_display = ["proposed", "kind", "outcome", "club", "character", "created"]
    list_filter = ["kind", "outcome", "club"]
    search_fields = ["proposed", "final_name", "character__name"]
    raw_id_fields = [
        "club",
        "character",
        "species",
        "character_class",
        "background",
        "reviewed_by",
    ]
    list_select_related = ["club", "character"]
