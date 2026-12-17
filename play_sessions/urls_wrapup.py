"""URL patterns for the one-screen wrap-up."""

from django.urls import path

from .views import wrapup

urlpatterns = [
    path("<int:pk>/wrap-up/", wrapup.wrapup, name="wrapup"),
]
