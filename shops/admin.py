from django.contrib import admin
from shops.models import Shop, ShopDepartment, ShopEnchantment, ShopStock


@admin.register(ShopEnchantment)
class ShopEnchantmentAdmin(admin.ModelAdmin):
    list_display = ["enchantment", "shop"]
    list_filter = ["shop__club"]
    search_fields = ["enchantment__name_pattern"]
    ordering = ["shop__name", "enchantment"]
    autocomplete_fields = ["enchantment"]
    list_select_related = ["shop", "enchantment"]


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "building", "silhouette", "street_position"]
    list_filter = ["club", "building"]
    search_fields = ["name", "keeper_name"]
    ordering = ["-club__created"]
    autocomplete_fields = ["club"]
    date_hierarchy = "club__created"
    list_select_related = ["club"]
    inlines = [ShopStockInline, ShopEnchantmentInline]


@admin.register(ShopStock)
class ShopStockAdmin(admin.ModelAdmin):
    list_display = ["shop", "item", "bundle_units", "quantity"]
    list_filter = ["shop__club"]
    search_fields = ["shop__name", "item__name"]
    ordering = ["shop", "item"]
    autocomplete_fields = ["shop", "item"]
    list_select_related = ["shop", "item"]


@admin.register(TownFixture)
class TownFixtureAdmin(admin.ModelAdmin):
    list_display = ["club", "kind", "building", "street_position"]
    list_filter = ["club", "kind", "building"]
    autocomplete_fields = ["club"]


@admin.register(ShopDepartment)
class ShopDepartmentAdmin(admin.ModelAdmin):
    list_display = ["shop", "tag", "position"]
    list_filter = ["shop__club"]
    search_fields = ["shop__name", "tag__name"]
    ordering = ["shop", "position"]
    autocomplete_fields = ["shop", "tag"]
    list_select_related = ["shop", "tag"]


@admin.register(Rotation)
class RotationAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "open_date", "close_date"]
    list_filter = ["club"]
    search_fields = ["name"]
    ordering = ["-open_date"]
    autocomplete_fields = ["club", "shops"]
    list_select_related = ["club"]