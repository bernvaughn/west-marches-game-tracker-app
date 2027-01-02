"""View and permission tests for the corral page and owner actions.

Covers U275, U276, U278, U279 and U285.
"""

import json

import pytest
from bs4 import BeautifulSoup
from django.test import Client
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from accounts.features import set_feature
from pets.models import Pet, PetHistory
from tests.browser import new_page, session_cookie

pytestmark = [pytest.mark.django_db, pytest.mark.story("U275")]


def _pet(
    character, name="Nibbles", active=False, shown=False, value_cp=10, status="owned", boon=""
):
    return Pet.objects.create(
        character=character,
        name=name,
        kind="cat",
        symbol="@",
        is_active=active,
        shown_to_others=shown,
        value_cp=value_cp,
        status=status,
        boon=boon,
    )


def _corral_url(club):
    return reverse("pets:corral", args=[club.slug])


# ---------------------------------------------------------------------------
# Listing
# ---------------------------------------------------------------------------


def test_three_pets_show_three_cards(club, player, character, login):
    """A character with 3 pets sees 3 cards (U275)."""
    for name in ("Nibbles", "Mittens", "Tigger"):
        _pet(character, name)
    client = login(player)
    response = client.get(_corral_url(club))
    assert response.status_code == 200
    content = response.content.decode()
    for name in ("Nibbles", "Mittens", "Tigger"):
        assert name in content
    # One card per pet: one symbol span per pet.
    assert content.count('class="wm-pet-symbol" aria-label') == 3


@pytest.mark.story("U278")
def test_corral_card_controls(club, player, character, login):
    pet = _pet(character)
    page = login(player).get(_corral_url(club))
    card = BeautifulSoup(page.content, "html.parser").select_one(f"#pet-card-{pet.pk}")
    assert card is not None
    assert "hx-target" not in card.attrs and "hx-swap" not in card.attrs
    assert "Value:" in card.get_text()
    assert card.select_one(f'label[for="rename-{pet.pk}"]').text == "New name"
    assert card.select_one(f"#rename-{pet.pk}")["name"] == "name"
    assert card.select_one("details button").text == "Save"
    assert card.select_one("a[data-app-modal]")["hx-get"] == reverse(
        "pets:sell", args=[club.slug, pet.pk]
    )


def test_no_pets_shows_empty_message(club, player, character, login):
    """A character with none sees the empty message (U275)."""
    client = login(player)
    response = client.get(_corral_url(club))
    assert response.status_code == 200
    assert "No pets yet. Your game master can award one." in response.content.decode()


def test_pagination_twenty_four_per_page(club, player, character, login):
    """25 pets -> page 1 shows 24 (U275)."""
    for i in range(25):
        _pet(character, f"Pet {i}")
    client = login(player)
    response = client.get(_corral_url(club))
    page = response.context["page_obj"]
    assert page.paginator.count == 25
    assert len(page.object_list) == 24


# ---------------------------------------------------------------------------
# Active pet
# ---------------------------------------------------------------------------


def test_switching_active_leaves_exactly_one_active(club, player, character, login):
    """Activating a pet leaves exactly one active pet and writes history (U276)."""
    first = _pet(character, "First", active=True)
    second = _pet(character, "Second")
    client = login(player)
    url = reverse("pets:activate", args=[club.slug, second.pk])
    response = client.post(url, {"active": "1"})
    assert response.status_code == 302
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.is_active is False
    assert second.is_active is True

    rows = PetHistory.objects.order_by("created")
    assert [r.kind for r in rows] == ["deactivated", "activated"]
    assert rows[0].pet_id == first.pk
    assert rows[1].pet_id == second.pk
    assert rows[0].actor_id == player.pk
    assert rows[1].actor_id == player.pk


def test_no_active_pet_leaves_none(club, player, character, login):
    """The 'No active pet' button posts active=0 and leaves no active pet (U276)."""
    pet = _pet(character, "Nibbles", active=True)
    client = login(player)
    url = reverse("pets:activate", args=[club.slug, pet.pk])
    response = client.post(url, {"active": "0"})
    assert response.status_code == 302
    pet.refresh_from_db()
    assert pet.is_active is False
    assert PetHistory.objects.filter(pet=pet, kind="deactivated").count() == 1


# ---------------------------------------------------------------------------
# Rename
# ---------------------------------------------------------------------------


def test_rename_new_name_shows_and_boon_ignored(club, player, character, login):
    """A renamed pet shows the new name; a posted boon is ignored (U278)."""
    pet = _pet(character, "Nibbles", boon="Old boon")
    client = login(player)
    url = reverse("pets:rename", args=[club.slug, pet.pk])
    response = client.post(url, {"name": "Mittens", "boon": "Hacked boon"})
    assert response.status_code == 302
    pet.refresh_from_db()
    assert pet.name == "Mittens"
    assert pet.boon == "Old boon"
    content = client.get(_corral_url(club)).content.decode()
    assert "Mittens" in content

    rows = PetHistory.objects.filter(pet=pet, kind="renamed")
    assert rows.count() == 1
    assert rows[0].old_value == {"name": "Nibbles"}
    assert rows[0].new_value == {"name": "Mittens"}
    assert rows[0].actor_id == player.pk


def test_rename_blank_refused(club, player, character, login):
    """A blank name is refused (U278)."""
    pet = _pet(character, "Nibbles")
    client = login(player)
    url = reverse("pets:rename", args=[club.slug, pet.pk])
    response = client.post(url, {"name": "   "})
    assert response.status_code == 302
    pet.refresh_from_db()
    assert pet.name == "Nibbles"


def test_rename_too_long_refused(club, player, character, login):
    """An 81-char name is refused (U278)."""
    pet = _pet(character, "Nibbles")
    client = login(player)
    url = reverse("pets:rename", args=[club.slug, pet.pk])
    response = client.post(url, {"name": "x" * 81})
    assert response.status_code == 302
    pet.refresh_from_db()
    assert pet.name == "Nibbles"


def test_rename_unchanged_writes_no_history(club, player, character, login):
    """Renaming to the same name writes no history (U278)."""
    pet = _pet(character, "Nibbles")
    client = login(player)
    url = reverse("pets:rename", args=[club.slug, pet.pk])
    response = client.post(url, {"name": "Nibbles"})
    assert response.status_code == 302
    assert PetHistory.objects.filter(pet=pet).count() == 0


# ---------------------------------------------------------------------------
# Show to others
# ---------------------------------------------------------------------------


@pytest.mark.browser
@pytest.mark.story("U279")
def test_visibility_switch_updates_badge_and_keeps_sell_modal(live_server, club, player, character):
    pet = _pet(character, value_cp=100)
    session_id = session_cookie(player)
    with sync_playwright() as pw:
        browser, page = new_page(pw, live_server, session_id, width=390)
        page.goto(live_server.url + _corral_url(club))
        card = page.locator(f"#pet-card-{pet.pk}")
        switch = card.get_by_role("switch", name="Shown to others")
        badge = card.locator(".wm-badge", has_text="Shown to others")
        switch.click()
        expect(badge).to_be_visible()
        expect(switch).to_be_focused()
        switch.press("Space")
        expect(badge).to_have_count(0)
        expect(switch).not_to_be_checked()
        card.get_by_role("link", name="Sell").click()
        expect(page.locator("#app-modal .modal-content")).to_be_visible()
        browser.close()


def test_show_on_and_off_writes_history(club, player, character, login):
    """Showing then hiding writes SHOWN then HIDDEN history (U279)."""
    pet = _pet(character, "Nibbles")
    client = login(player)
    url = reverse("pets:show", args=[club.slug, pet.pk])

    response = client.post(url, {"shown": "1"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Trigger" in response
    pet.refresh_from_db()
    assert pet.shown_to_others is True

    response = client.post(url, {"shown": "0"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    pet.refresh_from_db()
    assert pet.shown_to_others is False

    rows = PetHistory.objects.filter(pet=pet).order_by("created")
    assert [r.kind for r in rows] == ["shown", "hidden"]
    assert all(r.actor_id == player.pk for r in rows)


@pytest.mark.story("U279")
def test_show_htmx_returns_card_with_toast(club, player, character, login):
    """The HTMX show request returns the updated card and a toast (U279)."""
    pet = _pet(character, "Nibbles")
    client = login(player)
    url = reverse("pets:show", args=[club.slug, pet.pk])
    response = client.post(url, {"shown": "1"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    card = BeautifulSoup(response.content, "html.parser").select_one(f"#pet-card-{pet.pk}")
    assert card.select_one(".wm-badge").text == "Shown to others"
    assert card.select_one(f"#shown-{pet.pk}").has_attr("checked")
    assert card.select_one("a[data-app-modal]")
    trigger = json.loads(response["HX-Trigger"])
    assert trigger["toast"]["type"] == "success"

    hidden = client.post(url, {}, HTTP_HX_REQUEST="true")
    assert hidden.status_code == 200
    card = BeautifulSoup(hidden.content, "html.parser").select_one(f"#pet-card-{pet.pk}")
    assert not card.select_one(".wm-badge")
    assert not card.select_one(f"#shown-{pet.pk}").has_attr("checked")


@pytest.mark.story("U279")
def test_show_unchanged_returns_card_without_toast(club, player, character, login):
    pet = _pet(character, shown=True)
    url = reverse("pets:show", args=[club.slug, pet.pk])
    response = login(player).post(url, {"shown": "1"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert f'id="pet-card-{pet.pk}"' in response.content.decode()
    assert "HX-Trigger" not in response
    assert not PetHistory.objects.filter(pet=pet).exists()


def test_show_checkbox_wins_when_both_values_posted(club, player, character, login):
    """A ticked box turns the pet on even if a stray shown=0 is also posted.

    A real browser sending the old form (checkbox + hidden 0) posts
    shown=1&shown=0. The view reads getlist, so "1" wins and the pet is shown.
    """
    pet = _pet(character, "Nibbles")
    client = login(player)
    url = reverse("pets:show", args=[club.slug, pet.pk])
    response = client.post(url, {"shown": ["1", "0"]}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    pet.refresh_from_db()
    assert pet.shown_to_others is True


# ---------------------------------------------------------------------------
# Read-only: dead, archived, non-owner
# ---------------------------------------------------------------------------


def test_dead_owner_refused_and_page_read_only(club, player, character, login):
    """A dead owner gets 403 on rename/activate/show and the page renders no forms (U285)."""
    character.died_on = "2024-01-01"
    character.save()
    pet = _pet(character, "Nibbles", active=True)
    client = login(player)

    for url, data in (
        (reverse("pets:rename", args=[club.slug, pet.pk]), {"name": "Mittens"}),
        (reverse("pets:activate", args=[club.slug, pet.pk]), {"active": "1"}),
        (reverse("pets:show", args=[club.slug, pet.pk]), {"shown": "1"}),
    ):
        response = client.post(url, data)
        assert response.status_code == 403, url

    pet.refresh_from_db()
    assert pet.name == "Nibbles"
    assert pet.is_active is True
    assert pet.shown_to_others is False

    page = client.get(_corral_url(club))
    content = page.content.decode()
    # No owner action forms or HTMX endpoints render for a dead owner.
    assert reverse("pets:activate", args=[club.slug, pet.pk]) not in content
    assert reverse("pets:rename", args=[club.slug, pet.pk]) not in content
    assert reverse("pets:show", args=[club.slug, pet.pk]) not in content
    assert "hx-post" not in content


def test_archived_owner_refused(club, player, character, login):
    """An archived owner gets 403 on owner actions (U285)."""
    from django.utils import timezone

    character.archived_at = timezone.now()
    character.save()
    pet = _pet(character, "Nibbles")
    client = login(player)
    response = client.post(reverse("pets:rename", args=[club.slug, pet.pk]), {"name": "Mittens"})
    assert response.status_code == 403
    pet.refresh_from_db()
    assert pet.name == "Nibbles"


def test_undo_death_works_again(club, player, character, login):
    """Undoing death lets the owner act again (U285)."""
    character.died_on = "2024-01-01"
    character.save()
    character.died_on = None
    character.archived_at = None
    character.save()
    pet = _pet(character, "Nibbles")
    client = login(player)
    response = client.post(reverse("pets:rename", args=[club.slug, pet.pk]), {"name": "Mittens"})
    assert response.status_code == 302
    pet.refresh_from_db()
    assert pet.name == "Mittens"


def test_another_player_and_gm_refused(club, player, other_player, game_master, character, login):
    """Another player and a GM POST 403 and nothing changes (U285)."""
    pet = _pet(character, "Nibbles")
    for user in (other_player, game_master):
        client = login(user)
        before = PetHistory.objects.count()
        response = client.post(
            reverse("pets:rename", args=[club.slug, pet.pk]), {"name": "Mittens"}
        )
        assert response.status_code == 403
        assert PetHistory.objects.count() == before
        pet.refresh_from_db()
        assert pet.name == "Nibbles"


def test_other_clubs_pet_id_404(club, other_club, player, login):
    """Another club's pet id returns 404."""
    from accounts.models import Membership
    from player_characters.models import Character

    owner = Membership.objects.get(user=player, club=club)
    other_char = Character.objects.create(club=other_club, owner=owner, name="Other")
    pet = _pet(other_char, "OtherPet")
    client = login(player)
    response = client.post(reverse("pets:rename", args=[club.slug, pet.pk]), {"name": "Mittens"})
    assert response.status_code == 404


def test_anonymous_redirects_to_login(club, character):
    """An anonymous request redirects to login."""
    client = Client()
    pet = _pet(character, "Nibbles")
    response = client.post(reverse("pets:rename", args=[club.slug, pet.pk]), {"name": "Mittens"})
    login_url = reverse("login")
    assert response.status_code == 302
    assert response.url.startswith(login_url)


# ---------------------------------------------------------------------------
# Sell button
# ---------------------------------------------------------------------------


def test_sell_button_links_to_sell_modal(club, player, character, login):
    """The sell button links to pets:sell (U285)."""
    pet = _pet(character, "Nibbles", value_cp=100)
    client = login(player)
    content = client.get(_corral_url(club)).content.decode()
    sell_url = reverse("pets:sell", args=[club.slug, pet.pk])
    assert sell_url in content


def test_sell_disabled_with_reason_when_pays_zero(club, player, character, login):
    """With pet_sale_percent=0 the sell button is disabled and shows the reason."""
    _pet(character, "Nibbles", value_cp=10)
    club.pet_sale_percent = 0
    club.save()
    client = login(player)
    content = client.get(_corral_url(club)).content.decode()
    assert "disabled" in content
    assert "pay nothing" in content.lower()


# ---------------------------------------------------------------------------
# Feature off
# ---------------------------------------------------------------------------


def test_feature_off_gives_turned_off_page(club, player, login, club_features_off):
    """With pets off, the corral URL gives the turned off page (U287)."""
    set_feature(club, "pets", False)
    client = login(player)
    response = client.get(_corral_url(club))
    assert response.status_code == 404
    assert "turned off" in response.content.decode().lower()


@pytest.mark.story("U483")
@pytest.mark.parametrize("state", ["dead", "archived"])
def test_refusal_is_plain_text(club, player, character, login, state):
    from django.utils import timezone

    character.name = "<b>Aria</b>"
    if state == "dead":
        character.died_on = "2024-01-01"
    else:
        character.archived_at = timezone.now()
    character.save()
    pet = _pet(character, "Nibbles")
    response = login(player).post(
        reverse("pets:rename", args=[club.slug, pet.pk]), {"name": "Mittens"}
    )
    assert response.status_code == 403
    assert response["Content-Type"].startswith("text/plain")
    assert "<b>Aria</b>" in response.content.decode()
