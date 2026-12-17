"""Accounts URLs."""

from django.urls import path

from . import views

urlpatterns = [
    # ... other URLs ...
]

# Review inbox (I0)
urlpatterns += [
    path("review/", views.review_inbox, name="review_inbox"),
    path(
        "review/preview/<str:source>/<str:item_key>/",
        views.review_inbox_preview,
        name="review_inbox_preview",
    ),
    path("review/decide/", views.review_inbox_decide, name="review_inbox_decide"),
]
