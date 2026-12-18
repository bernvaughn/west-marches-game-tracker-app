"""URL patterns for sending characters to Improved Initiative."""

from django.urls import path

from .views.initiative import initiative_picker, initiative_send

urlpatterns = [
    path("<int:pk>/improved-initiative/", initiative_picker, name="initiative_picker"),
    path("<int:pk>/improved-initiative/send/", initiative_send, name="initiative_send"),
]
