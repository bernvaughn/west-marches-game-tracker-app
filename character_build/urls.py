"""URLs for character build pages."""

from django.urls import path

from . import views_marks

app_name = "character_build"

urlpatterns = [
    path("<int:pk>/proficiencies/", views_marks.marks, name="marks"),
]
