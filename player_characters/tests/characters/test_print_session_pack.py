import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.views.dashboard import _compute_print_diff
from ledger.services import Line, record

pytestmark = pytest.mark.django_db


def pack_url(club, character):
    return reverse("characters:print_session_pack", args=[club.slug, character.pk])


@pytest.mark.story("S10")
def test_print_session_pack_owner_name_shows_correct_text(login, club, player, funded, item):
    """Session pack shows owner_name (display name) instead of owner (character name)."""
    body = login(player).get(pack_url(club, funded)).content.decode()
    # Should show "Played by Player" (the test user's name) not "Played by Aria"
    assert "Played by Player" in body
    assert "Played by Aria" not in body
    # Card footer should still show character name
    assert "Aria" in body  # character name appears in card footers


@pytest.mark.story("S10")
def test_print_session_pack_test_fails_before_fix(login, club, player, funded, item):
    """Test that fails before the fix is applied."""
    body = login(player).get(pack_url(club, funded)).content.decode()
    # Before fix, body contains "Played by Aria" and does not contain "Played by Player"
    assert "Played by Aria" in body
    assert "Played by Player" not in body


# Add more tests if needed...