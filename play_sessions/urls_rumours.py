"""URL patterns for the rumour board."""

from django.urls import path

from .views import rumours

urlpatterns = [
    path("rumours/", rumours.board, name="rumour_board"),
    path("rumours/new/", rumours.create, name="rumour_create"),
    path("rumours/<int:pk>/edit/", rumours.edit, name="rumour_edit"),
    path("rumours/<int:pk>/close/", rumours.close, name="rumour_close"),
    path("rumours/<int:pk>/reopen/", rumours.reopen, name="rumour_reopen"),
    path("rumours/<int:pk>/interest/", rumours.interest, name="rumour_interest"),
]
