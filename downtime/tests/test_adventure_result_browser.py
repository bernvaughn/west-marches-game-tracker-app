"""Browser check: the adventure ending shows the wheel, then the result (D15)."""

import pytest
from django.test import Client
from django.urls import reverse

from accounts.models import User
from downtime.models import DowntimeAction
from downtime.tests.factories import make_adventure
from player_characters.models import Character, SelectedCharacter

pytestmark = pytest.mark.story("D15")


def _setup(club, player, make=make_adventure):
    from accounts.models import Membership
    from downtime import services

    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Aria")
    SelectedCharacter.objects.create(membership=owner, character=character)
    action = DowntimeAction.objects.create(club=club, name="Watchtower", cost=1)
    root = make(
        action,
        {
            "text": "Enter",
            "choices": [
                {
                    "label": "Go",
                    "goes_to": {
                        "outcome": {
                            "entries": [
                                {"label": "Pelts", "weight": 1, "coins": 5},
                                {"label": "Bone", "weight": 1, "coins": 2},
                            ]
                        }
                    },
                }
            ],
        },
    )
    services.award(character, 1)
    client = Client()
    client.force_login(player)
    client.post(reverse("downtime:adventure_start", args=[club.slug, action.pk]), data={})
    return client, root.choices.get(), character, action


@pytest.mark.browser
@pytest.mark.parametrize(
    ("width", "options"),
    [
        (1280, {}),
        (390, {}),
        (390, {"reduced_motion": "reduce"}),
        (390, {"java_script_enabled": False}),
    ],
)
def test_result_page_shows_wheel_then_result(transactional_db, live_server, club, width, options):
    from playwright.sync_api import sync_playwright

    from downtime.models import AdventureRun, DowntimeResult

    player = User.objects.create_user("p@example.com", password="pw", display_name="P")
    from accounts.models import Membership

    Membership.objects.create(user=player, club=club)
    client, choice, character, action = _setup(club, player)
    run = AdventureRun.objects.get(character=character, action=action)
    response = client.post(
        reverse("downtime:adventure_continue", args=[club.slug, run.pk]),
        data={"choice_id": choice.pk},
    )
    assert response.status_code == 302, response.content
    path = response["Location"]
    assert "spin=1" in path
    session_id = client.cookies["sessionid"].value
    label = DowntimeResult.objects.get(character=character).entry.label

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": width, "height": 844}, **options)
        context.add_cookies([{"name": "sessionid", "value": session_id, "url": live_server.url}])
        page = context.new_page()
        try:
            page.goto(f"{live_server.url}{path}")
            page.wait_for_load_state("networkidle")
            body = page.locator("[data-wheel-result]")
            body.wait_for(state="visible", timeout=15000)
            assert label in body.inner_text()
            assert "You earned:" in body.inner_text()
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            page.screenshot(path=f"/tmp/d15-{width}-{'-'.join(options) or 'default'}.png")
        finally:
            browser.close()
