"""URLs for the goals app. Each name points at a stub view in its slice's module.

Slices must not change this file.
"""

from django.urls import path

from .views.browse import detail, index
from .views.give import give
from .views.manage import close, create, edit
from .views.rewards import new_reward_action, plan_rewards, rewards, unplan_reward

app_name = "goals"

urlpatterns = [
    path("", index, name="index"),
    path("new/", create, name="create"),
    path("<int:goal_id>/", detail, name="detail"),
    path("<int:goal_id>/edit/", edit, name="edit"),
    path("<int:goal_id>/close/", close, name="close"),
    path("<int:goal_id>/give/", give, name="give"),
    path("<int:goal_id>/rewards/", rewards, name="rewards"),
    path("<int:goal_id>/rewards/new-action/", new_reward_action, name="new_reward_action"),
    path("<int:goal_id>/rewards/plan/", plan_rewards, name="plan_rewards"),
    path("<int:goal_id>/rewards/<int:reward_id>/unplan/", unplan_reward, name="unplan_reward"),
]
