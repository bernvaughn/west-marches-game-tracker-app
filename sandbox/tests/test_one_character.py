import uuid

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership, User
from downtime.services import balance
from player_characters.models import Character
from sandbox.models import DemoSandbox

pytestmark = [pytest.mark.django_db, pytest.mark.story("U343")]


def _sandbox():
    tag = uuid.uuid4().hex[:8]
    club = Club.objects.create(name=f"Demo {tag}", slug=f"demo-{tag}")
    visitor = User.objects.create_user(f"v{tag}@example.com", password="pw", display_name="V")
    Membership.objects.create(user=visitor, club=club)
    return DemoSandbox.objects.create(
        slot=1,
        club=club,
        visitor=visitor,
        claimed_at=timezone.now(),
        last_seen_at=timezone.now(),
    )


@override_settings(DEMO_MODE=True)
def test_demo_visitor_gets_one_character_with_points(client):
    sandbox = _sandbox()
    client.force_login(sandbox.visitor)
    url = reverse("characters:create", args=[sandbox.club.slug])
    response = client.post(url, {"name": "Pip"})
    assert response.status_code == 302
    character = Character.objects.get(club=sandbox.club)
    assert balance(character) == 3

    for response in (client.get(url), client.post(url, {"name": "Second"})):
        assert response.status_code == 302
        assert response["Location"] == reverse(
            "characters:detail", args=[sandbox.club.slug, character.pk]
        )
    assert Character.objects.filter(club=sandbox.club).count() == 1
    page = client.get(response["Location"])
    assert "The demo allows one character" in page.content.decode()


@pytest.mark.story("U919")
def test_demo_off_allows_a_second_character_and_gives_the_club_points(client, player, club):
    client.force_login(player)
    url = reverse("characters:create", args=[club.slug])
    before = Character.objects.filter(club=club).count()
    assert client.get(url).status_code == 200
    response = client.post(url, {"name": "Another"})
    assert response.status_code == 302
    assert Character.objects.filter(club=club).count() == before + 1
    assert balance(Character.objects.get(club=club, name="Another")) == 2
