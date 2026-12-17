from django.urls import path

from .views_year import year_current, year_review

app_name = "achievements_year"
urlpatterns = [
    path("<int:pk>/year/", year_current, name="current"),
    path("<int:pk>/year/<int:year>/", year_review, name="detail"),
]
