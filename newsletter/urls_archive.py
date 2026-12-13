"""URLs for the newsletter archive slice."""

from django.urls import path

from .views.archive import archive

urlpatterns = [
    path("", archive, name="archive"),
]
