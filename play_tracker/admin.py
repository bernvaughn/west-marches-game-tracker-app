from django.contrib import admin

from core.admin_club import club_column

from .models import PlayCopy, PlayCopyChange, RosterRow


@admin.register(PlayCopy)
class PlayCopyAdmin(admin.ModelAdmin):
    list_display = ["character", "name", "started_at", "deleted_at", "row_club"]
    row_club = club_column("character__club")
    list_filter = ["character__club"]
    readonly_fields = ["row_club"]
    search_fields = ["character__name", "name"]
    raw_id_fields = ["character", "started_by"]
    list_select_related = ["character__club"]


@admin.register(PlayCopyChange)
class PlayCopyChangeAdmin(admin.ModelAdmin):
    list_display = ["play_copy", "kind", "box_key", "summary", "at", "row_club"]
    row_club = club_column("play_copy__character__club")
    list_filter = ["kind", "play_copy__character__club"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["play_copy", "undoes", "by"]
    list_select_related = ["play_copy__character__club"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RosterRow)
class RosterRowAdmin(admin.ModelAdmin):
    list_display = [
        "session",
        "table_key",
        "character",
        "guest_slot",
        "label",
        "updated_at",
        "row_club",
    ]
    row_club = club_column("session__club")
    list_filter = ["session__club"]
    readonly_fields = ["row_club"]
    raw_id_fields = ["session", "character", "updated_by"]
    list_select_related = ["session__club", "character"]
