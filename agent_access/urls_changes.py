"""URLs for proposed change review pages."""

from django.urls import path

from .views import changes, changes_bulk

urlpatterns = [
    path("", changes.change_list, name="changes"),
    path("bulk-approve/confirm/", changes_bulk.change_bulk_confirm, name="change_bulk_confirm"),
    path("bulk-approve/", changes_bulk.change_bulk_approve, name="change_bulk_approve"),
    path("bulk-reject/", changes_bulk.change_bulk_reject, name="change_bulk_reject"),
    path("<int:pk>/", changes.change_detail, name="change_detail"),
    path("<int:pk>/approve/", changes.change_approve, name="change_approve"),
    path("<int:pk>/reject/", changes.change_reject, name="change_reject"),
    path("<int:pk>/edit/", changes.change_edit, name="change_edit"),
    path("<int:pk>/undo/", changes.change_undo, name="change_undo"),
    path(
        "<int:pk>/send-to-site-admins/",
        changes.change_forward_to_site_admins,
        name="change_send_to_site_admins",
    ),
]
