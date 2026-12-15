"""URLs for character build pages."""

from django.urls import path

from . import views_choices

app_name = "character_build"

urlpatterns = [
    path("<int:pk>/choices/", views_choices.choose, name="choices"),
]
