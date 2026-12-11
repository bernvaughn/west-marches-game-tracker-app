from django.urls import path

from .views import WishToggleView

app_name = "wishlist"

urlpatterns = [
    path("toggle/<int:item_pk>/", WishToggleView.as_view(), name="toggle"),
]
