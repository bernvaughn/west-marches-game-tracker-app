from django.contrib import admin

from core.models import ClubCatchUp, ClubExport, UsedFormToken


@admin.register(UsedFormToken)
class UsedFormTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "created")
    readonly_fields = ("token", "user", "created")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ClubCatchUp)
class ClubCatchUpAdmin(admin.ModelAdmin):
    list_display = ("club", "key", "source", "recorded_at", "app_version")
    list_filter = ("key", "source", "club")
    readonly_fields = ("club", "key", "source", "recorded_at", "app_version")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ClubExport)
class ClubExportAdmin(admin.ModelAdmin):
    list_display = ("club", "status", "created", "size_bytes", "expires_at")
    list_filter = ("status", "club")
    exclude = ("content",)
    readonly_fields = (
        "club",
        "requested_by",
        "status",
        "created",
        "started_at",
        "finished_at",
        "expires_at",
        "size_bytes",
        "error",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
