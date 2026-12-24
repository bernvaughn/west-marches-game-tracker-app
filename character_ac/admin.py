from django.contrib import admin

from core.admin_club import club_column

from .models import AcChange, CharacterAc, UnwornGearDismissal, WornItem


@admin.register(WornItem)
class WornItemAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "item", "role", "at", "row_club"]
    list_filter = ["role", "character__club"]
    search_fields = ["character__name", "item__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "item", "by"]
    list_select_related = ["character", "item", "character__club"]


@admin.register(CharacterAc)
class CharacterAcAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "method", "at", "row_club"]
    list_filter = ["method", "character__club"]
    search_fields = ["character__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "by"]
    list_select_related = ["character", "character__club"]


@admin.register(AcChange)
class AcChangeAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "kind", "item", "role", "at", "row_club"]
    list_filter = ["kind", "at", "character__club"]
    search_fields = ["character__name"]
    readonly_fields = ["character", "kind", "item", "role", "by", "at", "row_club"]
    date_hierarchy = "at"
    ordering = ["-at"]
    list_select_related = ["character", "item", "by", "character__club"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(UnwornGearDismissal)
class UnwornGearDismissalAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "item", "at", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "item__name"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["character", "item", "by"]
    list_select_related = ["character", "item", "character__club"]
