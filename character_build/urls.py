"""URLs for character build pages."""

from django.urls import path

from . import (
    views_abilities,
    views_adjust,
    views_choices,
    views_corrections,
    views_deck,
    views_hp,
    views_marks,
    views_preview,
)

app_name = "character_build"

urlpatterns = [
    path("preview/", views_preview.preview_page, name="preview"),
    path("<int:pk>/abilities/", views_abilities.abilities, name="abilities"),
    path("<int:pk>/abilities/roll/", views_abilities.roll, name="abilities_roll"),
    path("<int:pk>/abilities/undo/", views_abilities.undo, name="abilities_undo"),
    path(
        "<int:pk>/abilities/history/",
        views_abilities.history,
        name="abilities_history",
    ),
    path("<int:pk>/proficiencies/", views_marks.marks, name="marks"),
    path(
        "<int:pk>/numbers/<slug:target>/adjust/",
        views_adjust.adjust,
        name="number_adjust",
    ),
    path(
        "<int:pk>/numbers/<slug:target>/<slug:key>/adjust/",
        views_adjust.adjust,
        name="number_adjust_key",
    ),
    path("<int:pk>/choices/", views_choices.choose, name="choices"),
    path("<int:pk>/choices/cards/", views_deck.deck_start, name="choices_deck"),
    path("<int:pk>/choices/cards/done/", views_deck.done, name="choices_done"),
    path("<int:pk>/choices/cards/<int:feature_pk>/", views_deck.card, name="choices_card"),
    path(
        "<int:pk>/choices/cards/<int:feature_pk>/pick/",
        views_deck.pick,
        name="choices_pick",
    ),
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
    path("<int:pk>/hit-points/", views_hp.hit_points, name="hit_points"),
    path("<int:pk>/hit-points/history/", views_hp.history, name="hit_points_history"),
    path(
        "<int:pk>/hit-points/<int:row_pk>/clear/",
        views_hp.clear,
        name="hit_point_clear",
    ),
]
