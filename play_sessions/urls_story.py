"""URL patterns for "The story so far"."""

from django.urls import path

from .views import story

urlpatterns = [
    path("story/", story.story_page, name="story"),
]
