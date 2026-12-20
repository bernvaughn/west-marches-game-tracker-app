"""Club admin pages for spells."""

from django.urls import path

from . import views_admin, views_grants

app_name = "spell_admin"

urlpatterns = [
    path("features/<int:feature_pk>/grants/add/", views_grants.grant_add, name="grant_add"),
    path(
        "features/<int:feature_pk>/grants/<int:pk>/remove/",
        views_grants.grant_remove,
        name="grant_remove",
    ),
    path("", views_admin.spell_list, name="list"),
    path("new/", views_admin.spell_create, name="create"),
    path("<int:pk>/", views_admin.spell_detail, name="detail"),
    path("<int:pk>/edit/", views_admin.spell_edit, name="edit"),
    path("<int:pk>/turn-off/", views_admin.spell_turn_off, name="turn_off"),
    path("<int:pk>/turn-on/", views_admin.spell_turn_on, name="turn_on"),
    path("<int:pk>/delete/", views_admin.spell_delete, name="delete"),
]
