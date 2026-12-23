"""URL patterns for reviewing a table update."""

from django.urls import path

from .views import table_updates

urlpatterns = [
    path(
        "<int:pk>/table-updates/<int:update_pk>/",
        table_updates.table_update,
        name="table_update",
    ),
]
