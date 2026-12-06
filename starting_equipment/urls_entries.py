from django.urls import path

from .views import entries as entry_views

urlpatterns = [
    # Class entries
    path("class/", entry_views.ClassEntryListView.as_view(), name="class_entry_list"),
    path("class/new/", entry_views.ClassEntryCreateView.as_view(), name="class_entry_create"),
    path("class/<int:pk>/edit/", entry_views.ClassEntryEditView.as_view(), name="class_entry_edit"),
    path(
        "class/<int:pk>/delete/",
        entry_views.ClassEntryDeleteView.as_view(),
        name="class_entry_delete",
    ),
    # Background entries
    path(
        "background/", entry_views.BackgroundEntryListView.as_view(), name="background_entry_list"
    ),
    path(
        "background/new/",
        entry_views.BackgroundEntryCreateView.as_view(),
        name="background_entry_create",
    ),
    path(
        "background/<int:pk>/edit/",
        entry_views.BackgroundEntryEditView.as_view(),
        name="background_entry_edit",
    ),
    path(
        "background/<int:pk>/delete/",
        entry_views.BackgroundEntryDeleteView.as_view(),
        name="background_entry_delete",
    ),
    # Level coins
    path("level-coins/", entry_views.LevelCoinsListView.as_view(), name="level_coins_list"),
    path("level-coins/new/", entry_views.LevelCoinsCreateView.as_view(), name="level_coins_create"),
    path(
        "level-coins/<int:pk>/edit/",
        entry_views.LevelCoinsEditView.as_view(),
        name="level_coins_edit",
    ),
    path(
        "level-coins/<int:pk>/delete/",
        entry_views.LevelCoinsDeleteView.as_view(),
        name="level_coins_delete",
    ),
    # Magic entitlements
    path(
        "magic-entitlements/",
        entry_views.MagicEntitlementListView.as_view(),
        name="magic_entitlement_list",
    ),
    path(
        "magic-entitlements/new/",
        entry_views.MagicEntitlementCreateView.as_view(),
        name="magic_entitlement_create",
    ),
    path(
        "magic-entitlements/<int:pk>/edit/",
        entry_views.MagicEntitlementEditView.as_view(),
        name="magic_entitlement_edit",
    ),
    path(
        "magic-entitlements/<int:pk>/delete/",
        entry_views.MagicEntitlementDeleteView.as_view(),
        name="magic_entitlement_delete",
    ),
]
