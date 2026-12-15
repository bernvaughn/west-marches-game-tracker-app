"""URLs for character build pages."""

from django.urls import path

from . import views_choices, views_corrections

app_name = "character_build"

urlpatterns = [
    path("<int:pk>/choices/", views_choices.choose, name="choices"),
    path(
        "<int:pk>/choices/history/",
        views_corrections.history,
        name="choices_history",
    ),
    path(
        "<int:pk>/choices/history/<int:feature_pk>/<int:slot>/change/",
        views_corrections.change,
        name="choice_change",
    ),
    path(
        "<int:pk>/choices/history/<int:feature_pk>/<int:slot>/clear/",
        views_corrections.clear,
        name="choice_clear",
    ),
]
