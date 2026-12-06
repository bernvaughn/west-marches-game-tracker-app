"""URLs for magic starting items (S3, S4, S5)."""

from django.urls import path

from starting_equipment.views import magic

urlpatterns = [
    path(
        "characters/<int:character_pk>/magic/",
        magic.magic_step,
        name="magic_step",
    ),
    path(
        "characters/<int:character_pk>/magic/<int:slot_pk>/pick/",
        magic.magic_pick,
        name="magic_pick",
    ),
    path(
        "characters/<int:character_pk>/magic/<int:slot_pk>/request/",
        magic.magic_request,
        name="magic_request",
    ),
]
