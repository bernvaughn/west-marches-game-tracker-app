"""Tests for magic starting items views: step page and pick flow."""

import pytest
from django.urls import reverse

from player_characters.models import Character
from starting_equipment.magic import ensure_slots

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------


def url(name, club, *args):
    return reverse(f"starting_equipment:{name}", args=[club.slug, *args])


# ---------------------------------------------------------------------------
# Step page
# ---------------------------------------------------------------------------


def test_step_200_for_claimed_character(
    login, club, player, character_with_class_bg, magic_template
):
    """Step page returns 200 for a claimed level-5 character."""
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    client = login(player)
    r = client.get(url("magic_step", club, character_with_class_bg.pk))
    assert r.status_code == 200


def test_step_redirect_when_gear_unclaimed(
    login, club, player, character_with_class_bg, template, class_entry, bg_entry
):
    """Redirects to sheet when regular gear is unclaimed and gear exists."""
    character_with_class_bg.level = 5
    character_with_class_bg.starting_equipment_claimed = False
    character_with_class_bg.save()
    client = login(player)
    r = client.get(url("magic_step", club, character_with_class_bg.pk))
    assert r.status_code == 302
    assert r.url.startswith(
        reverse("characters:detail", args=[club.slug, character_with_class_bg.pk])
    )


def test_step_open_when_template_grants_nothing(
    login, club, player, character_with_class_bg, empty_template
):
    """Step opens when template grants nothing and character is not claimed."""
    character_with_class_bg.level = 1
    character_with_class_bg.starting_equipment_claimed = False
    character_with_class_bg.save()
    client = login(player)
    r = client.get(url("magic_step", club, character_with_class_bg.pk))
    assert r.status_code == 200


def test_step_404_for_stranger(
    login, club, player, club_admin, character_with_class_bg, magic_template
):
    """Non-owner non-admin gets 404."""
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    from accounts.models import Membership, User

    other_user = User.objects.create_user("stranger@example.com", password="pw")
    Membership.objects.create(user=other_user, club=club, is_club_admin=False, is_game_master=False)
    client = login(other_user)
    r = client.get(url("magic_step", club, character_with_class_bg.pk))
    assert r.status_code == 404


def test_step_404_for_other_club(
    login, club, other_club, player, club_admin, character_with_class_bg, magic_template
):
    """User from other club gets 404."""
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    from accounts.models import Membership, User

    # Create a membership for player in other_club
    other_membership = Membership.objects.create(
        user=player, club=other_club, is_club_admin=False, is_game_master=False
    )
    other_char = Character.objects.create(
        club=other_club,
        owner=other_membership,
        name="Other Club Fighter",
        char_class="Fighter",
        level=5,
        starting_equipment_claimed=True,
    )
    # Access with a stranger who has no relationship to other_club
    stranger = User.objects.create_user("stranger3@example.com", password="pw")
    client = login(stranger)
    r = client.get(url("magic_step", other_club, other_char.pk))
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Pick view
# ---------------------------------------------------------------------------


def test_pick_post_grants_item(
    login, club, player, character_with_class_bg, magic_template, make_magic_item
):
    """POST pick grants the item and redirects."""
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    slots = ensure_slots(character_with_class_bg, magic_template)
    slot = slots[0]
    item = make_magic_item(name="Potion", rarity="common")

    client = login(player)
    r = client.post(
        url("magic_pick", club, character_with_class_bg.pk, slot.pk),
        {"item": item.pk},
    )
    assert r.status_code == 302

    slot.refresh_from_db()
    assert slot.state == "picked"
    assert slot.item == item


def test_pick_slot_of_other_character_404(
    login, club, player, character_with_class_bg, magic_template, make_magic_item
):
    """Pick slot of another character returns 404."""
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    slots = ensure_slots(character_with_class_bg, magic_template)
    slot = slots[0]

    from accounts.models import Membership, User

    other_user = User.objects.create_user("otherplayer@example.com", password="pw")
    other_membership = Membership.objects.create(
        user=other_user, club=club, is_club_admin=False, is_game_master=False
    )
    other_char = Character.objects.create(
        club=club,
        owner=other_membership,
        name="Other Player Fighter",
        char_class="Fighter",
        level=5,
        starting_equipment_claimed=True,
    )
    client = login(player)
    r = client.get(url("magic_pick", club, other_char.pk, slot.pk))
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Slot label
# ---------------------------------------------------------------------------


def test_step_shows_slot_label(login, club, player, character_with_class_bg, magic_template):
    """Step page shows slot label like "Uncommon, 1 of 1"."""
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    ensure_slots(character_with_class_bg, magic_template)

    client = login(player)
    r = client.get(url("magic_step", club, character_with_class_bg.pk))
    assert r.status_code == 200
    content = r.content.decode()
    # At level 5: common x1, uncommon x1
    assert "Uncommon, 1 of 1" in content or "Common, 1 of 1" in content


# ---------------------------------------------------------------------------
# Regression tests for nested picker fix
# ---------------------------------------------------------------------------


@pytest.mark.story("U190")
def test_pick_modal_full_render_without_results_parameter(
    login, club, player, character_with_class_bg, magic_template
):
    """
    GET magic_pick without results=1 should return the full modal (HTMX).
    The response must contain the search input and the results div.
    """
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    ensure_slots(character_with_class_bg, magic_template)

    client = login(player)
    # Call magic_pick without results=1 parameter, with HX-Request header
    r = client.get(
        url(
            "magic_pick",
            club,
            character_with_class_bg.pk,
            character_with_class_bg.magic_slots.first().pk,
        ),
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 200
    content = r.content.decode()
    # Verify that the full modal is returned
    assert 'id="id_q"' in content  # search input should be present
    assert '<div id="picker-results">' in content  # results container should be present
    assert "Base plus enchantment" in content  # enchantment section should be present
    # Also check that the modal content is rendered (looks for a specific element)
    assert 'class="form-control"' in content  # input field class
    # The search input should have hx-vals with results=1
    assert "hx-vals" in content
    assert "results" in content
    assert '"1"' in content


@pytest.mark.story("U190")
def test_pick_modal_results_partial_with_results_parameter(
    login, club, player, character_with_class_bg, magic_template
):
    """
    GET magic_pick with results=1 should return only the results partial (HTMX).
    The response must NOT contain the search input or the "Base plus enchantment" section.
    """
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    ensure_slots(character_with_class_bg, magic_template)

    client = login(player)
    # Call magic_pick with results=1 parameter and a search query, with HX-Request header
    r = client.get(
        url(
            "magic_pick",
            club,
            character_with_class_bg.pk,
            character_with_class_bg.magic_slots.first().pk,
        ),
        {"q": "Aaa", "results": "1"},
        HTTP_HX_REQUEST="true",
    )
    assert r.status_code == 200
    content = r.content.decode()
    # Verify that only the results partial is returned
    assert 'id="id_q"' not in content  # search input should NOT be present
    # The partial does not include the #picker-results wrapper div (that's in the parent template)
    assert "Base plus enchantment" not in content  # enchantment section should NOT be present
    # Also check that the modal content is NOT rendered (no input field class)
    assert 'class="form-control"' not in content  # input field class should not be present
    # Should contain the "No items match" text
    assert "No items match" in content
