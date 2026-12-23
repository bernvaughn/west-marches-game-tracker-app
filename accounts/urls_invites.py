from django.urls import path

from .views import invite_links, join_requests

app_name = "invites"

urlpatterns = [
    path("links/", invite_links.links, name="links"),
    path("links/<int:pk>/off/", invite_links.link_off, name="link_off"),
    path("links/<int:pk>/auto/", invite_links.link_auto, name="link_auto"),
    path("links/<int:pk>/qr.svg", invite_links.link_qr, name="link_qr"),
    path("links/<int:pk>/poster/", invite_links.link_poster, name="link_poster"),
    path("requests/", join_requests.requests, name="requests"),
    path("requests/<int:pk>/approve/", join_requests.approve, name="approve"),
    path("requests/<int:pk>/decline/", join_requests.decline, name="decline"),
    path("requests/<int:pk>/resend/", join_requests.resend, name="resend"),
]
