"""Spell pick URLs. The views answer 404 until the pick pages land."""

from django.urls import path

from . import views_picks

app_name = "spells"

urlpatterns = [
    path("characters/<int:pk>/choose/", views_picks.choose, name="choose"),
    path("characters/<int:pk>/history/", views_picks.history, name="history"),
    path("characters/<int:pk>/picks/<int:pick_pk>/remove/", views_picks.remove, name="remove"),
]
