from django.urls import path

from starting_equipment.views import choices, magic_requests, requests
from starting_equipment.views.claim import claim_starting_equipment

urlpatterns = [
    path(
        "characters/<int:character_pk>/choices/",
        choices.choices,
        name="choices",
    ),
    path(
        "characters/<int:character_pk>/claim/",
        claim_starting_equipment,
        name="claim",
    ),
    path(
        "characters/<int:character_pk>/request/",
        requests.request_new,
        name="request_new",
    ),
    path(
        "requests/<int:pk>/decide/<slug:decision>/",
        requests.request_decide,
        name="request_decide",
    ),
    path(
        "requests/<int:pk>/decide/<slug:decision>/confirm/",
        requests.request_decide_confirm,
        name="request_decide_confirm",
    ),
    path(
        "requests/<int:pk>/status/",
        requests.request_status,
        name="request_status",
    ),
    # Magic item request admin decisions
    path(
        "requests/magic/<int:pk>/decide/<slug:decision>/confirm/",
        magic_requests.magic_request_decide_confirm,
        name="magic_request_decide_confirm",
    ),
    path(
        "requests/magic/<int:pk>/decide/<slug:decision>/",
        magic_requests.magic_request_decide,
        name="magic_request_decide",
    ),
]
