"""URLs for bundle review pages."""

from django.urls import path

from .views import bundles

urlpatterns = [
    path("<int:pk>/", bundles.bundle_detail, name="bundle_detail"),
    path("<int:pk>/approve/", bundles.bundle_approve, name="bundle_approve"),
    path("<int:pk>/reject/", bundles.bundle_reject, name="bundle_reject"),
    path("<int:pk>/undo/", bundles.bundle_undo, name="bundle_undo"),
    path(
        "<int:pk>/child/<int:child_pk>/approve/",
        bundles.bundle_child_approve,
        name="bundle_child_approve",
    ),
]
