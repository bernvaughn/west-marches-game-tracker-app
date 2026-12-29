"""URL patterns for the one-screen wrap-up."""

from django.urls import path

from .views import wrapup, wrapup_tables

urlpatterns = [
    path("<int:pk>/wrap-up/tables/", wrapup_tables.overview, name="wrapup_tables"),
    path("<int:pk>/wrap-up/no-loot/", wrapup_tables.no_loot, name="wrapup_no_loot"),
    path("<int:pk>/wrap-up/", wrapup.wrapup, name="wrapup"),
    path("<int:pk>/wrap-up/undo/", wrapup.wrapup_undo, name="wrapup_undo"),
]
