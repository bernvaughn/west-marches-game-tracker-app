from django.contrib import admin

from .models import AcChange, CharacterAc, WornItem


@admin.register(WornItem)
class WornItemAdmin(admin.ModelAdmin):
    list_display = ["character", "item", "role", "at"]
    list_filter = ["role"]
    search_fields = ["character__name", "item__name"]
    raw_id_fields = ["character", "item", "by"]
    list_select_related = ["character", "item"]


@admin.register(CharacterAc)
class CharacterAcAdmin(admin.ModelAdmin):
    list_display = ["character", "method", "at"]
    list_filter = ["method"]
    search_fields = ["character__name"]
    raw_id_fields = ["character", "by"]
    list_select_related = ["character"]


@admin.register(AcChange)
class AcChangeAdmin(admin.ModelAdmin):
    list_display = ["character", "kind", "item", "role", "at"]
    list_filter = ["kind", "at"]
    search_fields = ["character__name"]
    readonly_fields = ["character", "kind", "item", "role", "by", "at"]
    date_hierarchy = "at"
    ordering = ["-at"]
    list_select_related = ["character", "item", "by"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
