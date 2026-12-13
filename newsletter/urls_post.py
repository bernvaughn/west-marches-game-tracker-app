"""URLs for the post-issue edit slice."""

from django.urls import path

from .views.post import post_edit

urlpatterns = [
    path("session/<int:session_pk>/post/edit/", post_edit, name="post_edit"),
]
