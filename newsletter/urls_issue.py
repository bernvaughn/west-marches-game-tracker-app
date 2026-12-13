"""URLs for the newsletter issue slice."""

from django.urls import path

from .views.issue import issue
from .views.preview import preview

urlpatterns = [
    path("<int:pk>/", issue, name="issue"),
    path("<int:pk>/preview/", preview, name="preview"),
]
