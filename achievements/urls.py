from django.urls import path

from . import views

app_name = "achievements"
urlpatterns = [
    path("<int:pk>/achievements/give/", views.give, name="give"),
    path("<int:pk>/achievements/<int:achievement_pk>/remove/", views.remove, name="remove"),
]
