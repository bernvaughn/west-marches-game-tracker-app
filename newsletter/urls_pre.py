"""URLs for the pre-issue edit slice."""

from django.urls import path

from .views.pre import pre_edit

urlpatterns = [
    path("session/<int:session_pk>/pre/edit/", pre_edit, name="pre_edit"),
]
