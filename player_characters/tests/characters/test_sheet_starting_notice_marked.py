"""The sheet shows one starting gear notice, not two that contradict each other."""

import pytest
from django.urls import reverse
from django.utils import timezone

from starting_equipment.models import StartingEquipmentTemplate

pytestmark = [pytest.mark.django_db, pytest.mark.story("U516")]


@pytest.fixture
def unclaimed(club, character):
    StartingEquipmentTemplate.objects.create(club=club, name="Active", is_active=True)
    character.char_class = "Fighter"
    character.background = ""
    character.starting_equipment_claimed = False
    character.save()
    return character


def _html(client, club, character):
    url = reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})
    response = client.get(url)
    assert response.status_code == 200
    return response.content.decode()


def test_marked_done_hides_available_notice(club, login, player, club_admin, unclaimed):
    unclaimed.starting_items_marked_done_at = timezone.now()
    unclaimed.starting_items_marked_done_by = club_admin
    unclaimed.save()
    html = _html(login(player), club, unclaimed)
    assert "Starting equipment available" not in html
    assert 'aria-labelledby="sheet-notice-starting-equipment"' not in html
    assert "Starting items marked done" in html


def test_unmarked_shows_available_notice(club, login, player, unclaimed):
    html = _html(login(player), club, unclaimed)
    assert "Starting equipment available" in html
    assert "Starting items marked done" not in html
