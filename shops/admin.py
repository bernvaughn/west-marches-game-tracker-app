from django.contrib import admin

from core.admin_club import club_column

from .models import (
    FavoriteShop,
    Rotation,
    Shop,
    ShopBuyEntry,
    ShopBuyTagEntry,
    ShopDepartment,
    ShopEnchantment,
    ShopStock,
    ShopVisit,
    TownFixture,
)


class ShopStockInline(admin.TabularInline):
    model = ShopStock
    extra = 0
    show_change_link = True
    autocomplete_fields = ["item"]


class ShopEnchantmentInline(admin.TabularInline):
    model = ShopEnchantment
    extra = 0
    autocomplete_fields = ["enchantment"]


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "building", "silhouette", "street_position"]
    list_filter = ["club", "building", "is_starter"]
    search_fields = ["name", "keeper_name"]
    ordering = ["-club__created"]
    autocomplete_fields = ["club"]
    date_hierarchy = "club__created"
    list_select_related = ["club"]
    inlines = [ShopStockInline, ShopEnchantmentInline]
    fieldsets = (
        ("Main", {"fields": ("club", "name", "description", "is_starter")}),
        (
            "Keeper and pricing",
            {
                "fields": (
                    "keeper_name",
                    "keeper_description",
                    "sell_percent",
                    "buy_percent",
                )
            },
        ),
        (
            "Shopkeeper lines",
            {
                "fields": ("lines_first", "lines_return", "lines_sale", "lines_low_stock"),
                "classes": ("collapse",),
            },
        ),
        (
            "Appearance",
            {
                "fields": ("color", "silhouette", "building", "street_position", "symbol"),
                "classes": ("collapse",),
            },
        ),
    )


@admin.register(TownFixture)
class TownFixtureAdmin(admin.ModelAdmin):
    list_display = ["club", "kind", "building", "street_position"]
    list_filter = ["club", "kind", "building"]
    autocomplete_fields = ["club"]


@admin.register(ShopDepartment)
class ShopDepartmentAdmin(admin.ModelAdmin):
    row_club = club_column("shop__club")
    list_display = ["shop", "tag", "position", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["shop__club", "shop", "tag"]
    list_filter = ["shop__club"]
    search_fields = ["shop__name", "tag__name"]
    ordering = ["shop", "position"]
    autocomplete_fields = ["shop", "tag"]


@admin.register(ShopBuyEntry)
class ShopBuyEntryAdmin(admin.ModelAdmin):
    row_club = club_column("shop__club")
    list_display = ["shop", "item", "buy_percent", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["shop__club", "shop", "item"]
    list_filter = ["shop__club"]
    search_fields = ["shop__name", "item__name"]
    ordering = ["shop", "item"]
    autocomplete_fields = ["shop", "item"]


@admin.register(ShopStock)
class ShopStockAdmin(admin.ModelAdmin):
    row_club = club_column("shop__club")
    list_display = ["shop", "item", "bundle_units", "quantity", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["shop__club", "shop", "item"]
    list_filter = ["shop__club"]
    search_fields = ["shop__name", "item__name"]
    ordering = ["shop", "item"]
    autocomplete_fields = ["shop", "item"]


@admin.register(Rotation)
class RotationAdmin(admin.ModelAdmin):
    list_display = ["name", "club", "open_date", "close_date"]
    list_filter = ["club"]
    search_fields = ["name"]
    date_hierarchy = "open_date"
    ordering = ["-open_date"]
    autocomplete_fields = ["club", "shops"]
    list_select_related = ["club"]


@admin.register(FavoriteShop)
class FavoriteShopAdmin(admin.ModelAdmin):
    row_club = club_column("character__club")
    list_display = ["character", "content_object", "created_at", "row_club"]
    list_filter = ["character__club"]
    search_fields = ["character__name"]
    date_hierarchy = "created_at"
    ordering = ["-created_at"]
    autocomplete_fields = ["character"]
    readonly_fields = ["created_at", "row_club"]
    list_select_related = ["character", "character__club"]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.prefetch_related("content_object")


@admin.register(ShopBuyTagEntry)
class ShopBuyTagEntryAdmin(admin.ModelAdmin):
    row_club = club_column("shop__club")
    list_display = ["shop", "tag", "buy_percent", "row_club"]
    readonly_fields = ["row_club"]
    list_select_related = ["shop__club", "shop", "tag"]
    list_filter = ["shop__club"]
    search_fields = ["shop__name", "tag__name"]
    ordering = ["shop", "tag"]
    autocomplete_fields = ["shop", "tag"]


@admin.register(ShopVisit)
class ShopVisitAdmin(admin.ModelAdmin):
    row_club = club_column("shop__club")
    list_display = ["character", "shop", "first_seen", "last_seen", "row_club"]
    list_filter = ["shop__club"]
    search_fields = ["character__name", "shop__name"]
    autocomplete_fields = ["character", "shop"]
    readonly_fields = ["first_seen", "row_club"]
    list_select_related = ["character", "shop", "shop__club"]
    ordering = ["-last_seen"]
