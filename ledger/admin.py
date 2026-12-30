from django.contrib import admin

from core.admin_club import club_column

from .models import LedgerEntry, LedgerLine, LootParcel, LootParcelLine


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class LedgerLineInline(admin.TabularInline):
    model = LedgerLine
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LedgerEntry)
class LedgerEntryAdmin(ReadOnlyAdmin):
    list_display = ["id", "club", "character", "kind", "date"]
    list_filter = ["club", "kind"]
    date_hierarchy = "date"
    ordering = ["-date"]
    inlines = [LedgerLineInline]


@admin.register(LedgerLine)
class LedgerLineAdmin(ReadOnlyAdmin):
    row_club = club_column("entry__club")
    list_display = ["id", "entry", "row_club", "item", "quantity", "coins"]
    readonly_fields = ["row_club"]
    list_filter = ["entry__club"]
    list_select_related = ["entry", "entry__club", "item"]
    ordering = ["entry", "item"]


class LootParcelLineInline(admin.TabularInline):
    model = LootParcelLine
    fields = ["item", "quantity"]
    readonly_fields = ["item", "quantity"]
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LootParcel)
class LootParcelAdmin(ReadOnlyAdmin):
    list_display = [
        "name",
        "club",
        "kind",
        "one_time",
        "coins",
        "location",
        "created_by",
        "updated",
    ]
    list_filter = ["club", "kind", "one_time"]
    search_fields = ["name"]
    ordering = ["-updated"]
    list_select_related = ["club", "location", "created_by"]
    inlines = [LootParcelLineInline]


@admin.register(LootParcelLine)
class LootParcelLineAdmin(ReadOnlyAdmin):
    row_club = club_column("parcel__club")
    list_display = ["id", "parcel", "row_club", "item", "quantity"]
    readonly_fields = ["row_club"]
    list_filter = ["parcel__club"]
    list_select_related = ["parcel", "parcel__club", "item"]
    ordering = ["parcel", "item"]
