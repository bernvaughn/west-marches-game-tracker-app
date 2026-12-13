"""Admin registration for Pet and PetHistory models."""

from django.contrib import admin

from .history import record_history
from .models import Pet, PetHistory


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "status", "is_active", "shown_to_others")
    list_filter = ("status", "is_active", "shown_to_others")
    search_fields = ("name", "kind", "symbol")
    ordering = ("name", "pk")

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        is_new = not change
        old_data = None
        if change:
            old_obj = Pet.objects.get(pk=obj.pk)
            old_data = {
                "name": old_obj.name,
                "kind": old_obj.kind,
                "symbol": old_obj.symbol,
                "description": old_obj.description,
                "boon": old_obj.boon,
                "value_cp": old_obj.value_cp,
                "is_active": old_obj.is_active,
                "shown_to_others": old_obj.shown_to_others,
                "status": old_obj.status,
            }
        super().save_model(request, obj, form, change)
        if is_new:
            record_history(obj, "awarded", request.user)
        elif old_data:
            new_data = {
                "name": obj.name,
                "kind": obj.kind,
                "symbol": obj.symbol,
                "description": obj.description,
                "boon": obj.boon,
                "value_cp": obj.value_cp,
                "is_active": obj.is_active,
                "shown_to_others": obj.shown_to_others,
                "status": obj.status,
            }
            if old_data != new_data:
                record_history(obj, "edited", request.user, old_data, new_data)


@admin.register(PetHistory)
class PetHistoryAdmin(admin.ModelAdmin):
    list_display = ("pet", "kind", "created", "actor")
    list_filter = ("kind", "created", "actor")
    readonly_fields = ("pet", "created", "old_value", "new_value", "actor")
    search_fields = ("pet__name", "kind")
    ordering = ("-created", "pk")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
