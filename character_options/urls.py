"""URL configuration for character_options admin."""

from django.urls import path

from character_options import views, views_feats, views_subclasses

app_name = "character_options"
urlpatterns = [
    path("", views.index, name="index"),
    path(
        "classes/<int:class_pk>/subclasses/", views_subclasses.subclass_list, name="subclass_list"
    ),
    path(
        "classes/<int:class_pk>/subclasses/new/",
        views_subclasses.subclass_create,
        name="subclass_create",
    ),
    path(
        "classes/<int:class_pk>/subclasses/<int:pk>/edit/",
        views_subclasses.subclass_edit,
        name="subclass_edit",
    ),
    path(
        "classes/<int:class_pk>/subclasses/<int:pk>/archive/",
        views_subclasses.subclass_archive,
        name="subclass_archive",
    ),
    path(
        "classes/<int:class_pk>/subclasses/<int:pk>/restore/",
        views_subclasses.subclass_restore,
        name="subclass_restore",
    ),
    path(
        "classes/<int:class_pk>/subclasses/<int:pk>/delete/",
        views_subclasses.subclass_delete,
        name="subclass_delete",
    ),
    path(
        "classes/<int:class_pk>/subclasses/<int:pk>/move/",
        views_subclasses.subclass_move,
        name="subclass_move",
    ),
    path("feats/", views_feats.feat_list, name="feat_list"),
    path("feats/new/", views_feats.feat_create, name="feat_create"),
    path("feats/<int:pk>/edit/", views_feats.feat_edit, name="feat_edit"),
    path("feats/<int:pk>/archive/", views_feats.feat_archive, name="feat_archive"),
    path("feats/<int:pk>/restore/", views_feats.feat_restore, name="feat_restore"),
    path("feats/<int:pk>/delete/", views_feats.feat_delete, name="feat_delete"),
    path("feats/<int:pk>/move/", views_feats.feat_move, name="feat_move"),
    path("<slug:kind>/", views.list_options, name="list"),
    path("<slug:kind>/new/", views.create_option_view, name="create"),
    path("<slug:kind>/<int:pk>/edit/", views.edit_option, name="edit"),
    path("<slug:kind>/<int:pk>/archive/", views.archive_option, name="archive"),
    path("<slug:kind>/<int:pk>/restore/", views.restore_option, name="restore"),
    path("<slug:kind>/<int:pk>/delete/", views.delete_option, name="delete"),
    path("<slug:kind>/<int:pk>/move/", views.move_option_view, name="move"),
]
