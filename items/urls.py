"""URL configuration for items app."""
from django.urls import path

from . import views


urlpatterns = [
    path("picker/search/", views.PickerSearchView.as_view(), name="picker_search"),
    path("spell-scrolls/", views.SpellScrollView.as_view(), name="spell_scrolls"),
]