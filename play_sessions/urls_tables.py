"""URL patterns for session tables."""

from django.urls import path

from .views import session_guests, tables

urlpatterns = [
    path("<int:pk>/tables/add/", tables.table_add, name="table_add"),
    path("<int:pk>/tables/<int:table_pk>/remove/", tables.table_remove, name="table_remove"),
    path("<int:pk>/tables/<int:table_pk>/guest/", tables.table_guest, name="table_guest"),
    path("<int:pk>/guest-gms/add/", session_guests.session_guest_add, name="session_guest_add"),
    path(
        "<int:pk>/guest-gms/<int:guest_pk>/remove/",
        session_guests.session_guest_remove,
        name="session_guest_remove",
    ),
]
