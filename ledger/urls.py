from django.urls import path

from . import views, views_parcels

app_name = "ledger"

urlpatterns = [
    path("", views.index, name="index"),
    path("character/<int:pk>/", views.character_history, name="character_history"),
    path("parcels/", views_parcels.parcel_list, name="parcels"),
    path("parcels/new/", views_parcels.parcel_create, name="parcel_create"),
    path("parcels/<int:pk>/edit/", views_parcels.parcel_edit, name="parcel_edit"),
    path("parcels/<int:pk>/delete/", views_parcels.parcel_delete, name="parcel_delete"),
    path("parcels/<int:pk>/prefill/", views_parcels.parcel_prefill_view, name="parcel_prefill"),
    path("parcels/prefill/", views_parcels.parcel_form_view, name="parcel_form_view"),
]
