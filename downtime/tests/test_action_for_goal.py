import pytest
from django.test import RequestFactory
from django.urls import reverse

from downtime.models import DowntimeAction
from downtime.views.actions import GoalHold, new_action_for_goal

pytestmark = pytest.mark.django_db

DATA = {
    "name": "Salvage",
    "description": "Dig.",
    "cost": "2",
    "start_date": "",
    "end_date": "",
    "entries-TOTAL_FORMS": "1",
    "entries-INITIAL_FORMS": "0",
    "entries-MIN_NUM_FORMS": "0",
    "entries-MAX_NUM_FORMS": "1000",
    "entries-0-label": "Scrap",
    "entries-0-weight": "3",
    "entries-0-order": "0",
    "entries-0-coins_pp": "",
    "entries-0-coins_gp": "",
    "entries-0-coins_sp": "",
    "entries-0-coins_cp": "",
    "entries-0-items-TOTAL_FORMS": "0",
    "entries-0-items-INITIAL_FORMS": "0",
    "entries-0-items-MIN_NUM_FORMS": "0",
    "entries-0-items-MAX_NUM_FORMS": "1000",
}


def _request(club, user):
    request = RequestFactory().post("/x/", DATA)
    request.user = user
    request.club = club
    request.session = {}
    request._messages = type("M", (), {"add": lambda *a, **k: None})()
    return request


@pytest.mark.story("U1296")
def test_saves_held_calls_after_save_and_redirects(club, club_admin):
    seen = []
    hold = GoalHold("Bridge", "/back/", seen.append)
    response = new_action_for_goal(_request(club, club_admin), hold)
    action = DowntimeAction.objects.get(name="Salvage")
    assert action.held_by_goal
    assert seen == [action]
    assert response.status_code == 302 and response.url == "/back/"


@pytest.mark.story("U1296")
def test_a_failing_after_save_leaves_no_action(club, club_admin):
    def boom(action):
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        new_action_for_goal(_request(club, club_admin), GoalHold("Bridge", "/back/", boom))
    assert not DowntimeAction.objects.filter(name="Salvage").exists()


@pytest.mark.story("U1295")
def test_plain_new_action_page_is_unchanged(club, login, club_admin):
    response = login(club_admin).post(reverse("downtime:action_new", args=[club.slug]), DATA)
    assert response.status_code == 302
    assert response.url == reverse("downtime:actions", args=[club.slug])
    assert not DowntimeAction.objects.get(name="Salvage").held_by_goal
