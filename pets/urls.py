"""URLs for the pets app.

Thirteen names matching the design table. Each points at a stub view in its
slice's own module under ``pets/views/``. Stub views accept ``club_slug`` and
``pet_id``; slices must not change this file.
"""

from django.urls import path

from .views.corral import activate, corral, rename, show
from .views.detail import detail, edit, reassign, remove
from .views.manage import copy, create, manage
from .views.sell import sell
from .views.shared import shared

app_name = "pets"

urlpatterns = [
    # Corral slice (views/corral.py)
    path("corral/", corral, name="corral"),
    path("<int:pet_id>/activate/", activate, name="activate"),
    path("<int:pet_id>/rename/", rename, name="rename"),
    path("<int:pet_id>/show/", show, name="show"),
    # Shared slice (views/shared.py)
    path("club/", shared, name="shared"),
    # Manage slice (views/manage.py)
    path("manage/", manage, name="manage"),
    path("new/", create, name="create"),
    path("<int:pet_id>/copy/", copy, name="copy"),
    # Detail slice (views/detail.py)
    path("<int:pet_id>/", detail, name="detail"),
    path("<int:pet_id>/edit/", edit, name="edit"),
    path("<int:pet_id>/remove/", remove, name="remove"),
    path("<int:pet_id>/reassign/", reassign, name="reassign"),
    # Sell slice (views/sell.py)
    path("<int:pet_id>/sell/", sell, name="sell"),
]
