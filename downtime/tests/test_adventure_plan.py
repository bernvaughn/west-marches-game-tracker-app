import pytest
from django.urls import reverse

from accounts.models import User
from config import plans
from downtime import services
from downtime.models import AdventurePrompt, DowntimeAction, DowntimeEntry
from downtime.tests.factories import make_adventure
from sandbox.models import DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U383")]

TREE = {
    "text": "Enter the woods",
    "choices": [{"label": "Go", "goes_to": {"outcome": {"entries": []}}}],
}


def _owner(plan):
    return User.objects.create_user(
        f"{plan}-owner@example.com", password="pw", display_name="Owner", plan=plan
    )


@pytest.fixture
def adventure(club):
    action = DowntimeAction.objects.create(club=club, name="Quest", cost=1)
    make_adventure(action, TREE)
    return action


def _urls(club, action):
    return {
        "builder": reverse("downtime:adventure_builder", args=[club.slug, action.pk]),
        "start": reverse("downtime:adventure_start", args=[club.slug, action.pk]),
        "play": reverse("downtime:play", args=[club.slug]),
    }


def test_free_club_builder_and_start_show_notice(login, club, club_admin, character, adventure):
    club.owner = _owner(plans.FREE)
    club.save()
    urls = _urls(club, adventure)
    client = login(club_admin)
    for method in (client.get, client.post):
        response = method(urls["builder"])
        assert response.status_code == 403
        assert "needs the Plus plan" in response.content.decode()
        assert "/plans/" in response.content.decode()
    for method in (client.get, client.post):
        response = method(urls["start"])
        assert response.status_code == 403
        assert "needs the Plus plan" in response.content.decode()
    assert AdventurePrompt.objects.filter(action=adventure).exists()


def test_free_club_play_page_marks_adventure_and_plain_action_works(
    login, club, player, character, adventure
):
    club.owner = _owner(plans.FREE)
    club.save()
    plain = DowntimeAction.objects.create(club=club, name="Plain", cost=1)
    DowntimeEntry.objects.create(action=plain, label="Win", weight=1, order=0)
    services.award(character, 1)
    client = login(player)
    body = client.get(_urls(club, adventure)["play"]).content.decode()
    assert "Needs Plus" in body
    assert _urls(club, adventure)["start"] not in body
    response = client.post(
        reverse("downtime:spend", args=[club.slug, plain.pk]), HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 200
    assert services.balance(character) == 0


def test_free_club_action_form_hides_builder_link(login, club, club_admin, adventure):
    club.owner = _owner(plans.FREE)
    club.save()
    response = login(club_admin).get(
        reverse("downtime:action_edit", args=[club.slug, adventure.pk])
    )
    body = response.content.decode()
    assert "Mini adventures need the Plus plan." in body
    assert _urls(club, adventure)["builder"] not in body


def test_plus_club_keeps_adventures(login, club, club_admin, player, character, adventure):
    club.owner = _owner(plans.PLUS)
    club.save()
    urls = _urls(club, adventure)
    assert login(club_admin).get(urls["builder"]).status_code == 200
    assert login(player).get(urls["start"]).status_code == 200
    assert urls["start"] in login(player).get(urls["play"]).content.decode()


def test_sandbox_club_keeps_adventures(login, club, club_admin, adventure):
    club.owner = _owner(plans.FREE)
    club.save()
    DemoSandbox.objects.create(slot=1, club=club, visitor=club_admin)
    assert login(club_admin).get(_urls(club, adventure)["builder"]).status_code == 200
