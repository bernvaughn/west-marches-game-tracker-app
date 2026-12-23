from django.contrib import admin

from .models import PlayCopy, PlayCopyChange, RosterRow


@admin.register(PlayCopy)
class PlayCopyAdmin(admin.ModelAdmin):
    list_display = ["character", "name", "started_at", "deleted_at"]
    search_fields = ["character__name", "name"]
    raw_id_fields = ["character", "started_by"]
    list_select_related = ["character"]


@admin.register(PlayCopyChange)
class PlayCopyChangeAdmin(admin.ModelAdmin):
    list_display = ["play_copy", "kind", "box_key", "summary", "at"]
    list_filter = ["kind"]
    raw_id_fields = ["play_copy", "undoes", "by"]
    list_select_related = ["play_copy"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RosterRow)
class RosterRowAdmin(admin.ModelAdmin):
    list_display = ["session", "table_key", "character", "guest_slot", "label", "updated_at"]
    raw_id_fields = ["session", "character", "updated_by"]
    list_select_related = ["session", "character"]
