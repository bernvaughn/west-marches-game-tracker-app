from django.urls import path

from . import views_decline, views_grant, views_request, views_rewards

app_name = "rewards"

urlpatterns = [
    path("characters/<int:pk>/rewards/ask/", views_request.request_new, name="request_new"),
    path("characters/<int:pk>/rewards/", views_rewards.character_rewards, name="character_rewards"),
    path(
        "characters/<int:pk>/rewards/<int:session_pk>/nothing/",
        views_rewards.mark_nothing,
        name="mark_nothing",
    ),
    path(
        "characters/<int:pk>/rewards/before/dismiss/",
        views_rewards.outside_dismiss,
        name="outside_dismiss",
    ),
    path("notices/<int:pk>/reward/", views_rewards.reward_moment, name="reward_moment"),
    path("rewards/requests/<int:pk>/grant/", views_grant.grant, name="grant"),
    path("rewards/grants/<int:pk>/undo/", views_grant.grant_undo, name="grant_undo"),
    path("rewards/requests/<int:pk>/decline/", views_decline.decline, name="decline"),
]
