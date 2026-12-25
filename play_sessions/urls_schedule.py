"""URL patterns for the schedule feature."""

from django.urls import path

from .views import schedule

urlpatterns = [
    path("new/", schedule.session_create, name="session_create"),
    path("<int:pk>/edit/", schedule.session_edit, name="session_edit"),
    path("<int:pk>/cancel/", schedule.session_cancel, name="session_cancel"),
    path(
        "<int:pk>/cancel/confirm/",
        schedule.session_cancel_confirm,
        name="session_cancel_confirm",
    ),
    path("<int:pk>/uncancel/", schedule.session_uncancel, name="session_uncancel"),
    path(
        "<int:pk>/cancel-reason/",
        schedule.session_cancel_reason,
        name="session_cancel_reason",
    ),
]
