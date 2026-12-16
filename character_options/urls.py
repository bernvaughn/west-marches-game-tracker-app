"""URL configuration for character_options admin."""

from django.urls import path

from character_options import views, views_custom, views_feats, views_features, views_subclasses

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
    path(
        "<slug:source_kind>/<int:source_pk>/features/",
        views_features.feature_list,
        name="feature_list",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/new/",
        views_features.feature_create,
        name="feature_create",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/edit/",
        views_features.feature_edit,
        name="feature_edit",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/archive/",
        views_features.feature_archive,
        name="feature_archive",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/restore/",
        views_features.feature_restore,
        name="feature_restore",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/delete/",
        views_features.feature_delete,
        name="feature_delete",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/move/",
        views_features.feature_move,
        name="feature_move",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/options/add/",
        views_features.option_add,
        name="feature_option_add",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/options/<int:opt_pk>/edit/",
        views_features.option_edit,
        name="feature_option_edit",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/options/<int:opt_pk>/archive/",
        views_features.option_archive,
        name="feature_option_archive",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/options/<int:opt_pk>/restore/",
        views_features.option_restore,
        name="feature_option_restore",
    ),
    path(
        "<slug:source_kind>/<int:source_pk>/features/<int:pk>/options/<int:opt_pk>/delete/",
        views_features.option_delete,
        name="feature_option_delete",
    ),
    path("feats/", views_feats.feat_list, name="feat_list"),
    path("feats/new/", views_feats.feat_create, name="feat_create"),
    path("feats/<int:pk>/edit/", views_feats.feat_edit, name="feat_edit"),
    path("feats/<int:pk>/archive/", views_feats.feat_archive, name="feat_archive"),
    path("feats/<int:pk>/restore/", views_feats.feat_restore, name="feat_restore"),
    path("feats/<int:pk>/delete/", views_feats.feat_delete, name="feat_delete"),
    path("feats/<int:pk>/move/", views_feats.feat_move, name="feat_move"),
    path("custom/", views_custom.custom_values, name="custom_values"),
    path("custom/add/", views_custom.custom_add, name="custom_add"),
    path("custom/match/", views_custom.custom_match, name="custom_match"),
    path("custom/keep/", views_custom.custom_keep, name="custom_keep"),
    path("custom/dismiss/", views_custom.custom_dismiss_prompt, name="custom_dismiss"),
    path("<slug:kind>/", views.list_options, name="list"),
    path("<slug:kind>/new/", views.create_option_view, name="create"),
    path("<slug:kind>/<int:pk>/edit/", views.edit_option, name="edit"),
    path("<slug:kind>/<int:pk>/archive/", views.archive_option, name="archive"),
    path("<slug:kind>/<int:pk>/restore/", views.restore_option, name="restore"),
    path("<slug:kind>/<int:pk>/delete/", views.delete_option, name="delete"),
    path("<slug:kind>/<int:pk>/move/", views.move_option_view, name="move"),
]
