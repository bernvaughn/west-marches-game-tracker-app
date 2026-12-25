import pytest
from django.urls import reverse

from goals.urls import urlpatterns

pytestmark = [pytest.mark.django_db, pytest.mark.story("U540")]

NAMES = {
    "index": False,
    "create": False,
    "detail": True,
    "edit": True,
    "close": True,
    "give": True,
    "rewards": True,
    "plan_rewards": True,
    "new_reward_action": True,
    "unplan_reward": True,
}


def _url(club, name):
    args = [club.slug, *([1] if NAMES[name] else [])]
    return reverse(f"goals:{name}", args=args)


def test_all_names_registered():
    assert {p.name for p in urlpatterns} == set(NAMES)


@pytest.mark.parametrize(
    "name",
    [
        n
        for n in NAMES
        if n
        not in {
            "index",
            "create",
            "edit",
            "close",
            "give",
            "rewards",
            "plan_rewards",
            "new_reward_action",
            "unplan_reward",
        }
    ],
)
def test_stub_gives_404_to_a_member(club, player, login, name):
    assert login(player).get(_url(club, name)).status_code == 404
