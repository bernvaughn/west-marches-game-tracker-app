"""URL patterns for session tables."""

from django.urls import path

from .views import tables

urlpatterns = [
    path("<int:pk>/tables/add/", tables.table_add, name="table_add"),
    path("<int:pk>/tables/<int:table_pk>/remove/", tables.table_remove, name="table_remove"),
    path("<int:pk>/tables/<int:table_pk>/guest/", tables.table_guest, name="table_guest"),
]
