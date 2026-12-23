from django.urls import path

from . import views
from .views import bulk as bulk_views
from .views import enchantments as enchantment_views
from .views import picker as picker_views
from .views import sheet_export, sheet_grid, sheet_import
from .views import spell_scrolls as spell_scroll_views
from .views import tags as tag_views

app_name = "items"
urlpatterns = [
    path("", views.IndexView.as_view(), name="index"),
    path("new/", views.CreateView.as_view(), name="create"),
    path("references/", views.ReferencesView.as_view(), name="references"),
    # Spell scroll import (club admin only)
    path("spell-scrolls/", spell_scroll_views.spell_scrolls, name="spell_scrolls"),
    # Tag management (club admin only)
    path("bulk-tag/", tag_views.bulk_tag, name="bulk_tag"),
    path("bulk-untag/", tag_views.bulk_untag, name="bulk_untag"),
    path("bulk-retire/", bulk_views.bulk_retire, name="bulk_retire"),
    path("tags/", tag_views.tag_list, name="tags"),
    path("tags/new/", tag_views.tag_create, name="tag_create"),
    path("tags/<int:pk>/rename/", tag_views.tag_rename, name="tag_rename"),
    path("tags/<int:pk>/retire/", tag_views.tag_retire, name="tag_retire"),
    path("tags/<int:pk>/restore/", tag_views.tag_restore, name="tag_restore"),
    path("tags/<int:pk>/delete/", tag_views.tag_delete, name="tag_delete"),
    path("sheet/export.csv", sheet_export.sheet_export_csv, name="sheet_export_csv"),
    path("sheet/import/", sheet_import.sheet_import_csv, name="sheet_import_csv"),
    path("sheet/grid/", sheet_grid.sheet_grid, name="sheet_grid"),
    path("<int:pk>/", views.DetailView.as_view(), name="detail"),
    path("<int:pk>/details-modal/", views.DetailsModalView.as_view(), name="details_modal"),
    path("<int:pk>/loot-preview/", views.LootPreviewView.as_view(), name="loot_preview"),
    path("<int:pk>/where-to-buy/", views.WhereToBuyView.as_view(), name="where_to_buy"),
    path("<int:pk>/edit/", views.EditView.as_view(), name="edit"),
    path("<int:pk>/convert/", views.ConvertView.as_view(), name="convert"),
    path("<int:pk>/retire/", views.RetireView.as_view(), name="retire"),
    path("<int:pk>/restore/", views.RestoreView.as_view(), name="restore"),
    path("<int:pk>/delete/", views.DeleteView.as_view(), name="delete"),
    path("loot-cards/", views.LootCardsPickerView.as_view(), name="loot_cards_picker"),
    path("loot-cards/print/", views.LootCardsPrintView.as_view(), name="loot_cards_print"),
    path("picker/search/", views.PickerSearchView.as_view(), name="picker_search"),
    path(
        "picker/enchantments/",
        picker_views.EnchantmentListView.as_view(),
        name="picker_enchantments",
    ),
    path(
        "picker/enchantments/<int:pk>/bases/",
        picker_views.EnchantmentBasesView.as_view(),
        name="picker_enchantment_bases",
    ),
    path(
        "picker/enchantments/<int:pk>/resolve/",
        picker_views.EnchantmentResolveView.as_view(),
        name="picker_enchantment_resolve",
    ),
    path("enchantments/", enchantment_views.enchantment_list, name="enchantments"),
    path("enchantments/new/", enchantment_views.enchantment_create, name="enchantment_create"),
    path(
        "enchantments/preview/",
        enchantment_views.enchantment_preview,
        name="enchantment_preview",
    ),
    path(
        "enchantments/<int:pk>/edit/", enchantment_views.enchantment_edit, name="enchantment_edit"
    ),
    path(
        "enchantments/<int:pk>/retire/",
        enchantment_views.enchantment_retire,
        name="enchantment_retire",
    ),
    path(
        "enchantments/<int:pk>/restore/",
        enchantment_views.enchantment_restore,
        name="enchantment_restore",
    ),
    path(
        "enchantments/<int:pk>/delete/",
        enchantment_views.enchantment_delete,
        name="enchantment_delete",
    ),
]
