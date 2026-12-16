from django.contrib import admin

from core.models import UsedFormToken


@admin.register(UsedFormToken)
class UsedFormTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "created")
    readonly_fields = ("token", "user", "created")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
