from django.contrib import admin

from .models import CharacterSpell, CharacterSpellChange, FeatureSpell, Spell, SpellSwapOffer


@admin.register(Spell)
class SpellAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "level", "school", "edition", "is_active"]
    list_filter = ["level", "school", "edition", "is_srd"]
    search_fields = ["name"]
    raw_id_fields = ["club"]
    filter_horizontal = ["classes"]


@admin.register(FeatureSpell)
class FeatureSpellAdmin(admin.ModelAdmin):
    raw_id_fields = ["feature", "spell"]


@admin.register(CharacterSpell)
class CharacterSpellAdmin(admin.ModelAdmin):
    list_display = ["character", "spell", "source_key", "list", "at"]
    search_fields = ["character__name", "spell__name"]
    raw_id_fields = ["character", "spell", "by"]
    list_select_related = ["character", "spell"]


@admin.register(CharacterSpellChange)
class CharacterSpellChangeAdmin(admin.ModelAdmin):
    list_display = ["character", "spell_name", "action", "at"]
    list_filter = ["action"]
    search_fields = ["character__name", "spell_name"]
    raw_id_fields = ["character", "spell", "by"]
    list_select_related = ["character"]


@admin.register(SpellSwapOffer)
class SpellSwapOfferAdmin(admin.ModelAdmin):
    list_display = ["character", "source_label", "class_level", "pool", "state", "created_at"]
    list_filter = ["state", "pool"]
    search_fields = ["character__name"]
    raw_id_fields = ["character", "closed_by"]
    list_select_related = ["character"]
