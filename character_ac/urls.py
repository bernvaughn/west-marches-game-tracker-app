from django.urls import path

from . import views_method, views_worn

app_name = "character_ac"

urlpatterns = [
    path("<int:pk>/ac/method/", views_method.method, name="method"),
    path("<int:pk>/ac/worn/<int:item_pk>/", views_worn.worn, name="worn"),
    path("<int:pk>/ac/wear/", views_worn.wear_suggested, name="wear_suggested"),
    path("<int:pk>/ac/unworn/dismiss/", views_worn.dismiss_unworn, name="dismiss_unworn"),
]
