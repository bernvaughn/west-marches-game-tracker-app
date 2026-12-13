from django.contrib import admin

from .models import Enchantment


@admin.register(Enchantment)
class EnchantmentAdmin(admin.ModelAdmin):
    list_display = ("name_pattern", "club", "flat_cp", "rarity", "retired")
    list_filter = ("retired", "rarity", "club")
    search_fields = ("name_pattern",)
    ordering = ("name_pattern",)
