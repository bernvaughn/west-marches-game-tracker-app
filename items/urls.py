from django.urls import path

from . import views
from .views import tags as tag_views

app_name = "items"
urlpatterns = [
    path("", views.IndexView.as_view(), name="index"),
    path("new/", views.CreateView.as_view(), name="create"),
    path("references/", views.ReferencesView.as_view(), name="references"),
    # Tag management (club admin only)
    path("tags/", tag_views.tag_list, name="tags"),
    path("tags/new/", tag_views.tag_create, name="tag_create"),
    path("tags/<int:pk>/rename/", tag_views.tag_rename, name="tag_rename"),
    path("tags/<int:pk>/retire/", tag_views.tag_retire, name="tag_retire"),
    path("tags/<int:pk>/restore/", tag_views.tag_restore, name="tag_restore"),
    path("tags/<int:pk>/delete/", tag_views.tag_delete, name="tag_delete"),
    path("<int:pk>/", views.DetailView.as_view(), name="detail"),
    path("<int:pk>/details-modal/", views.DetailsModalView.as_view(), name="details_modal"),
    path("<int:pk>/where-to-buy/", views.WhereToBuyView.as_view(), name="where_to_buy"),
    path("<int:pk>/edit/", views.EditView.as_view(), name="edit"),
    path("<int:pk>/convert/", views.ConvertView.as_view(), name="convert"),
    path("<int:pk>/retire/", views.RetireView.as_view(), name="retire"),
    path("<int:pk>/restore/", views.RestoreView.as_view(), name="restore"),
    path("<int:pk>/delete/", views.DeleteView.as_view(), name="delete"),
    path("loot-cards/", views.LootCardsPickerView.as_view(), name="loot_cards_picker"),
    path("loot-cards/print/", views.LootCardsPrintView.as_view(), name="loot_cards_print"),
    path("picker/search/", views.PickerSearchView.as_view(), name="picker_search"),
    # Enchantment management (club admin only)
    path("enchantments/", views.EnchantmentListView.as_view(), name="enchantments"),
    path("enchantments/new/", views.EnchantmentCreateView.as_view(), name="enchantment_create"),
    path("enchantments/<int:pk>/edit/", views.EnchantmentEditView.as_view(), name="enchantment_edit"),
    path("enchantments/<int:pk>/retire/", views.EnchantmentRetireView.as_view(), name="enchantment_retire"),
    path("enchantments/<int:pk>/restore/", views.EnchantmentRestoreView.as_view(), name="enchantment_restore"),
    path("enchantments/<int:pk>/delete/", views.EnchantmentDeleteView.as_view(), name="enchantment_delete"),
    path("enchantments/preview/", views.enchantment_preview, name="enchantment_preview"),
]