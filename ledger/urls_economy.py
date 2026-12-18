from django.urls import path

from . import views_economy

app_name = "economy"

urlpatterns = [
    path("", views_economy.index, name="index"),
]
