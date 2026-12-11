"""Tests for the Print session pack button on the character detail page."""

import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_owner_sees_print_session_pack_button(login, club, player, funded):
    """Owner sees the Print session pack button on the character detail page."""
    url = reverse("characters:detail", args=[club.slug, funded.pk])
    response = login(player).get(url)
    assert response.status_code == 200

    body = response.content.decode()
    # Button should be present
    assert "Print session pack" in body
    # Should have the modal URL
    modal_url = reverse("accounts:print_session_pack_modal", args=[club.slug, funded.pk])
    assert f'hx-get="{modal_url}"' in body
    # Should have data-app-modal
    assert "data-app-modal" in body
    # Should have the printer icon (bootstrap-icons sprite reference)
    assert "#printer" in body


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["game_master", "club_admin", "site_admin"])
def test_non_owner_does_not_see_button(request, login, club, funded, who):
    """GM, club admin, site admin do not see the Print session pack button."""
    user = request.getfixturevalue(who)
    url = reverse("characters:detail", args=[club.slug, funded.pk])
    response = login(user).get(url)
    assert response.status_code == 200

    body = response.content.decode()
    # Button should NOT be present
    assert "Print session pack" not in body


@pytest.mark.django_db
def test_other_player_does_not_see_button(login, club, other_player, funded):
    """Other players do not see the Print session pack button."""
    url = reverse("characters:detail", args=[club.slug, funded.pk])
    response = login(other_player).get(url)
    assert response.status_code == 200

    body = response.content.decode()
    # Button should NOT be present
    assert "Print session pack" not in body


@pytest.mark.django_db
def test_button_has_correct_tooltip(login, club, player, funded):
    """The button has the correct tooltip title."""
    url = reverse("characters:detail", args=[club.slug, funded.pk])
    response = login(player).get(url)
    body = response.content.decode()

    # Check the tooltip title
    assert (
        'title="Print a session pack: character sheet, item cards, ready quests, and map options."'
        in body
    )
