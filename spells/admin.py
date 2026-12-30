from django.contrib import admin

from core.admin_club import club_column

from .models import CharacterSpell, CharacterSpellChange, FeatureSpell, Spell, SpellSwapOffer


@admin.register(Spell)
class SpellAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "level", "school", "edition", "is_active"]
    list_filter = ["level", "school", "edition", "is_srd", "club"]
    search_fields = ["name"]
    raw_id_fields = ["club"]
    filter_horizontal = ["classes"]


@admin.register(FeatureSpell)
class FeatureSpellAdmin(admin.ModelAdmin):
    row_club = club_column("feature__club")
    list_display = ["feature", "spell", "row_club"]
    list_filter = ["feature__club"]
    search_fields = ["feature__name", "spell__name"]
    list_select_related = ["feature__club"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["feature", "option", "spell"]


@admin.register(CharacterSpell)
class CharacterSpellAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "spell", "source_key", "list", "at", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "spell__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "spell", "by"]
    list_select_related = ["character", "spell", "character__club"]


@admin.register(CharacterSpellChange)
class CharacterSpellChangeAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "spell_name", "action", "at", "row_club"]
    list_filter = ["action", "character__club"]
    search_fields = ["character__name", "spell_name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "spell", "by"]
    list_select_related = ["character", "character__club"]


@admin.register(SpellSwapOffer)
class SpellSwapOfferAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = [
        "character",
        "source_label",
        "class_level",
        "pool",
        "state",
        "created_at",
        "row_club",
    ]
    list_filter = ["state", "pool", "character__club"]
    search_fields = ["character__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "closed_by"]
    list_select_related = ["character", "character__club"]
