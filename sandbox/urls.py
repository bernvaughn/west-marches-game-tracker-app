from django.urls import path

from sandbox import views_claim, views_room, views_session

app_name = "sandbox"

urlpatterns = [
    path("", views_claim.landing, name="landing"),
    path("start/", views_claim.start, name="start"),
    path("end/", views_session.end, name="end"),
    path("room.json", views_room.room, name="room"),
]
