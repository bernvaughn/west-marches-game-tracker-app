"""URLs for the publish/correct slice."""

from django.urls import path

from .views.publish import correct, publish

urlpatterns = [
    path("<int:pk>/publish/", publish, name="publish"),
    path("<int:pk>/correct/", correct, name="correct"),
]
