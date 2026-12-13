"""Admin registration for Pet and PetHistory models."""

from django.contrib import admin
from .models import Pet, PetHistory


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    list_display = ('name', 'kind', 'status', 'is_active', 'shown_to_others')
    list_filter = ('status', 'is_active', 'shown_to_others')
    search_fields = ('name', 'kind', 'symbol')
    ordering = ('name', 'pk')


@admin.register(PetHistory)
class PetHistoryAdmin(admin.ModelAdmin):
    list_display = ('pet', 'kind', 'created', 'actor')
    list_filter = ('kind', 'created', 'actor')
    readonly_fields = ('pet', 'created', 'old_value', 'new_value', 'actor')
    search_fields = ('pet__name', 'kind')
    ordering = ('-created', 'pk')