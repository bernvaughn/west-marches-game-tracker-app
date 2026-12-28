from django.urls import path

from .views import (
    browse,
    buy,
    disenchant,
    enchant,
    lines,
    manage,
    manage_buy_list,
    manage_enchantments,
    player_shop,
    rotations,
    sell,
    sell_junk,
)

app_name = "shops"
urlpatterns = [
    path("", browse.IndexView.as_view(), name="index"),
    path("<int:shop_id>/", browse.ShopDetailView.as_view(), name="detail"),
    path("<int:shop_id>/stock/", browse.StockFragmentView.as_view(), name="stock_fragment"),
    path(
        "<int:shop_id>/greeting/", browse.GreetingFragmentView.as_view(), name="greeting_fragment"
    ),
    path(
        "<int:shop_id>/enchanting/",
        browse.EnchantingFragmentView.as_view(),
        name="enchanting_fragment",
    ),
    path("<int:shop_id>/favorite/", browse.FavoriteToggleView.as_view(), name="favorite_toggle"),
    path(
        "stall/<int:character_id>/favorite/",
        browse.FavoriteToggleView.as_view(),
        name="stall_favorite_toggle",
    ),
    path("<int:shop_id>/lines/", lines.shop_lines, name="shop_lines"),
    path("<int:shop_id>/buy/<int:stock_id>/", buy.buy, name="buy"),
    path("<int:shop_id>/enchant/<int:line_id>/", enchant.enchant, name="enchant"),
    path(
        "<int:shop_id>/remove-enchantment/<int:item_id>/",
        disenchant.remove_enchantment,
        name="remove_enchantment",
    ),
    path("<int:shop_id>/sell/<int:item_id>/", sell.sell_item, name="sell_item"),
    path("<int:shop_id>/sell-junk/", sell_junk.sell_junk, name="sell_junk"),
    path("sell-junk-pick/", sell_junk.pick_shop, name="sell_junk_pick"),
    path("stall/<int:character_id>/", player_shop.player_shop, name="player_shop"),
    path(
        "stall/<int:character_id>/buy/<int:item_id>/",
        player_shop.buy,
        name="player_shop_buy",
    ),
    path("manage/", manage.shop_list, name="manage_list"),
    path("manage/street/", manage.street_settings, name="street_settings"),
    path(
        "manage/street-editor/",
        manage.street_editor,
        name="street_editor",
    ),
    path("manage/new/", manage.shop_create, name="manage_create"),
    path("manage/stock/add/", manage.stock_add_pick, name="stock_add_pick"),
    path("manage/<int:shop_id>/", manage.shop_edit, name="manage_edit"),
    path("manage/<int:shop_id>/stock/new/", manage.stock_add, name="stock_add"),
    path("manage/<int:shop_id>/stock/<int:stock_id>/", manage.stock_edit, name="stock_edit"),
    path(
        "manage/<int:shop_id>/stock/<int:stock_id>/remove/",
        manage.stock_remove,
        name="stock_remove",
    ),
    path("manage/<int:shop_id>/buy-list/new/", manage_buy_list.buy_entry_add, name="buy_entry_add"),
    path(
        "manage/<int:shop_id>/buy-list/<int:entry_id>/",
        manage_buy_list.buy_entry_edit,
        name="buy_entry_edit",
    ),
    path(
        "manage/<int:shop_id>/buy-list/tags/new/",
        manage_buy_list.buy_tag_entry_add,
        name="buy_tag_entry_add",
    ),
    path(
        "manage/<int:shop_id>/buy-list/tags/<int:entry_id>/remove/",
        manage_buy_list.buy_tag_entry_remove,
        name="buy_tag_entry_remove",
    ),
    path(
        "manage/<int:shop_id>/buy-list/<int:entry_id>/remove/",
        manage_buy_list.buy_entry_remove,
        name="buy_entry_remove",
    ),
    path(
        "manage/<int:shop_id>/enchantments/new/",
        manage_enchantments.enchantment_line_add,
        name="enchantment_line_add",
    ),
    path(
        "manage/<int:shop_id>/enchantments/<int:line_id>/",
        manage_enchantments.enchantment_line_edit,
        name="enchantment_line_edit",
    ),
    path(
        "manage/<int:shop_id>/enchantments/<int:line_id>/remove/",
        manage_enchantments.enchantment_line_remove,
        name="enchantment_line_remove",
    ),
    path("rotations/", rotations.rotation_list, name="rotation_list"),
    path("rotations/new/", rotations.rotation_create, name="rotation_create"),
    path("rotations/<int:rotation_id>/", rotations.rotation_edit, name="rotation_edit"),
    path(
        "rotations/<int:rotation_id>/delete/",
        rotations.rotation_delete,
        name="rotation_delete",
    ),
    path(
        "rotations/<int:rotation_id>/copy-stock/",
        rotations.rotation_copy_stock,
        name="rotation_copy_stock",
    ),
]
