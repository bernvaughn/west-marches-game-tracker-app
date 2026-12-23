"""Read-only admin for wishlist entries."""

from django.contrib import admin

from core.admin_club import club_column

from .models import WishlistEntry


class ReadOnlyAdmin(admin.ModelAdmin):
    """Base admin that disables add, change, and delete."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WishlistEntry)
class WishlistEntryAdmin(ReadOnlyAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "item", "created", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["character__club", "item"]
    list_filter = ["character__club"]
    search_fields = ["character__name", "item__name"]
    ordering = ["-created"]
    autocomplete_fields = ["character", "item"]
