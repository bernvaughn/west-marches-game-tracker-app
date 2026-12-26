"""Spell URLs: the member spell pages and the spell pick pages."""

from django.urls import path

from . import views_browse, views_picks, views_swaps

app_name = "spells"

urlpatterns = [
    path("", views_browse.spell_list, name="list"),
    path("<int:pk>/", views_browse.spell_detail, name="detail"),
    path("<int:pk>/text/", views_browse.spell_text, name="text"),
    path("characters/<int:pk>/choose/", views_picks.choose, name="choose"),
    path("characters/<int:pk>/history/", views_picks.history, name="history"),
    path("characters/<int:pk>/picks/<int:pick_pk>/remove/", views_picks.remove, name="remove"),
    path("characters/<int:pk>/swaps/<int:offer_pk>/", views_swaps.swap, name="swap"),
]
