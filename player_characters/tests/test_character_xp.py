"""Tests for the Add XP and Level Up views (S2)."""

import pytest
from django.urls import reverse

from character_build.tests import hp_factories
from player_characters.models import Character
from player_characters.xp_adjust import XPError, adjust_xp

pytestmark = [pytest.mark.django_db]


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def xp_add_url(club, character):
    return reverse("characters:xp_add", kwargs={"club_slug": club.slug, "pk": character.pk})


def level_up_url(club, character):
    return reverse("characters:level_up", kwargs={"club_slug": club.slug, "pk": character.pk})


def _set(character, **fields):
    Character.objects.filter(pk=character.pk).update(**fields)
    character.refresh_from_db()


# --- Add XP tests ---


def test_owner_can_add_xp(club, login, player, character):
    _set(character, xp=1000, level=2)
    client = login(player)
    resp = client.post(
        xp_add_url(club, character), {"xp": 500, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.xp == 1500
    assert resp.url == detail_url(club, character)


def test_owner_sees_adjust_xp_on_sheet(club, login, player, character):
    _set(character, xp=1000, level=2)
    content = login(player).get(detail_url(club, character)).content.decode()
    adjust_url = reverse("characters:xp_adjust", args=[club.slug, character.pk])
    assert f'hx-get="{adjust_url}?' in content
    assert "Adjust XP" in content


def test_owner_sees_adjust_xp_on_dashboard(club, login, player, character):
    _set(character, xp=1000, level=2)
    dashboard_url = reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug})
    content = login(player).get(dashboard_url).content.decode()
    adjust_url = reverse("characters:xp_adjust", args=[club.slug, character.pk])
    assert f'hx-get="{adjust_url}?' in content
    assert "Adjust XP" in content


@pytest.mark.parametrize("bad_xp", [0, -1, "abc", "1.5", "", "1000001"])
def test_bad_xp_shows_error_and_changes_nothing(club, login, player, character, bad_xp):
    _set(character, xp=1000, level=2)
    client = login(player)
    resp = client.post(
        xp_add_url(club, character), {"xp": bad_xp, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.xp == 1000
    # Follow redirect to see error message
    resp2 = client.get(resp.url)
    messages = [m.message for m in resp2.context["messages"]]
    assert any("Enter a whole number" in m for m in messages)


def test_add_xp_over_cap_shows_error(club, login, player, character):
    _set(character, xp=9_900_000, level=20)
    client = login(player)
    resp = client.post(
        xp_add_url(club, character), {"xp": 200_000, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.xp == 9_900_000
    resp2 = client.get(resp.url)
    messages = [m.message for m in resp2.context["messages"]]
    assert any("exceed" in m for m in messages)


def test_blank_xp_offers_adjustment_on_sheet(club, login, player, character):
    _set(character, xp=None, level=2)
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Adjust XP" in content
    assert "No XP yet" in content


def test_blank_xp_dashboard_omits_progress_controls(club, login, player, character):
    _set(character, xp=None, level=2)
    dashboard_url = reverse("accounts:player_dashboard", kwargs={"club_slug": club.slug})
    content = login(player).get(dashboard_url).content.decode()
    assert "Adjust XP" not in content


def test_blank_xp_post_changes_nothing(club, login, player, character):
    _set(character, xp=None, level=2)
    client = login(player)
    resp = client.post(
        xp_add_url(club, character), {"xp": 100, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.xp is None
    resp2 = client.get(resp.url)
    messages = [m.message for m in resp2.context["messages"]]
    assert any("Set starting XP" in m for m in messages)


def test_non_owner_post_returns_403(club, login, other_player, character):
    _set(character, xp=1000, level=2)
    client = login(other_player)
    resp = client.post(
        xp_add_url(club, character), {"xp": 100, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_game_master_post_returns_403(club, login, game_master, character):
    _set(character, xp=1000, level=2)
    client = login(game_master)
    resp = client.post(
        xp_add_url(club, character), {"xp": 100, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_superuser_post_returns_403(club, login, site_admin, character):
    _set(character, xp=1000, level=2)
    client = login(site_admin)
    resp = client.post(
        xp_add_url(club, character), {"xp": 100, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_dead_character_no_form_and_403(club, login, player, character):
    _set(character, xp=1000, level=2, died_on="2024-01-01")
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Adjust XP" not in content
    client = login(player)
    resp = client.post(
        xp_add_url(club, character), {"xp": 100, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_add_xp_nonexistent_character_404(club, login, player):
    """A POST for a missing character returns 404, not 500."""
    client = login(player)
    resp = client.post(
        reverse("characters:xp_add", kwargs={"club_slug": club.slug, "pk": 99999}),
        {"xp": 100},
    )
    assert resp.status_code == 404


def test_level_up_nonexistent_character_404(club, login, player):
    """A POST for a missing character returns 404, not 500."""
    client = login(player)
    resp = client.post(
        reverse("characters:level_up", kwargs={"club_slug": club.slug, "pk": 99999}),
        {"level": 5},
    )
    assert resp.status_code == 404


def test_archived_character_no_form_and_403(club, login, player, character):
    _set(character, xp=1000, level=2, archived_at="2024-01-01T00:00:00Z")
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Adjust XP" not in content
    client = login(player)
    resp = client.post(
        xp_add_url(club, character), {"xp": 100, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_add_xp_locked_path_adds_from_locked_value(club, login, player, character):
    """add_xp reads XP from the locked row, not the unlocked instance."""
    _set(character, xp=1000, level=2)
    client = login(player)
    resp = client.post(
        xp_add_url(club, character), {"xp": 500, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.xp == 1500


def test_add_xp_cap_check_uses_locked_value(club, player, character):
    """Cap check reads XP from the locked row, not from the instance passed in."""
    _set(character, xp=9_900_000, level=20)
    stale = Character.objects.get(pk=character.pk)
    stale.xp = 1000  # stale in memory only; the database still holds 9,900,000
    with pytest.raises(XPError, match="exceed"):
        adjust_xp(stale, action="add", amount=200_000, user=player, club=club)
    character.refresh_from_db()
    assert character.xp == 9_900_000


# --- Level Up tests ---


def test_level_up_sets_level_and_redirects_with_leveled(club, login, player, character):
    _set(character, xp=6500, level=4)  # 6500 XP = level 5
    client = login(player)
    resp = client.post(
        level_up_url(club, character), {"level": 5, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    assert "?leveled=5" in resp.url
    character.refresh_from_db()
    assert character.level == 5


def test_level_up_shows_fanfare_on_redirect(club, login, player, character):
    _set(character, xp=6500, level=4)
    client = login(player)
    resp = client.post(
        level_up_url(club, character), {"level": 5, "next": detail_url(club, character)}
    )
    # Follow redirect to see fanfare
    resp2 = client.get(resp.url)
    content = resp2.content.decode()
    assert "Level 5!" in content
    assert "data-fanfare" in content
    assert "data-wm-reveal" in content
    assert "data-wm-live" in content


def test_level_up_button_present_when_ready(club, login, player, character):
    _set(character, xp=6500, level=4)
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Level up to 5" in content
    assert level_up_url(club, character) in content


def test_level_up_button_absent_when_not_ready(club, login, player, character):
    _set(character, xp=6499, level=4)  # Not enough XP for level 5
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Level up to" not in content


def test_level_up_post_when_not_ready_changes_nothing(club, login, player, character):
    _set(character, xp=6499, level=4)
    client = login(player)
    resp = client.post(
        level_up_url(club, character), {"level": 5, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.level == 4
    resp2 = client.get(resp.url)
    messages = [m.message for m in resp2.context["messages"]]
    assert any("You cannot level up right now" in m for m in messages)


def test_stale_level_value_changes_nothing(club, login, player, character):
    _set(character, xp=6500, level=4)  # Ready for level 5
    # Post level 6 (stale)
    client = login(player)
    resp = client.post(
        level_up_url(club, character), {"level": 6, "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    character.refresh_from_db()
    assert character.level == 4
    resp2 = client.get(resp.url)
    messages = [m.message for m in resp2.context["messages"]]
    assert any("You cannot level up right now" in m for m in messages)


def test_plain_page_load_never_changes_level(club, login, player, character):
    _set(character, xp=6500, level=4)
    resp = login(player).get(detail_url(club, character))
    assert resp.status_code == 200
    character.refresh_from_db()
    assert character.level == 4


def test_leveled_wrong_level_shows_no_fanfare(club, login, player, character):
    _set(character, xp=6500, level=5)  # Already level 5
    # Visit with ?leveled=4 (wrong)
    url = detail_url(club, character) + "?leveled=4"
    content = login(player).get(url).content.decode()
    assert "Level 4!" not in content
    assert "data-fanfare" not in content


def test_fanfare_absent_for_non_owner(club, login, player, other_player, character):
    _set(character, xp=6500, level=5)
    # Other player visits with ?leveled=5
    url = detail_url(club, character) + "?leveled=5"
    content = login(other_player).get(url).content.decode()
    assert "Level 5!" not in content
    assert "data-fanfare" not in content


def test_unsafe_next_falls_back_to_sheet(club, login, player, character):
    _set(character, xp=1000, level=2)
    client = login(player)
    resp = client.post(
        xp_add_url(club, character),
        {"xp": 100, "next": "http://evil.com/steal"},
    )
    assert resp.status_code == 302
    assert resp.url == detail_url(club, character)


def test_level_up_unsafe_next_falls_back_to_sheet(club, login, player, character):
    _set(character, xp=6500, level=4)
    client = login(player)
    resp = client.post(
        level_up_url(club, character),
        {"level": 5, "next": "http://evil.com/steal"},
    )
    assert resp.status_code == 302
    assert resp.url == detail_url(club, character) + "?leveled=5"


def test_non_owner_level_up_returns_403(club, login, other_player, character):
    _set(character, xp=6500, level=4)
    client = login(other_player)
    resp = client.post(
        level_up_url(club, character), {"level": 5, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_game_master_level_up_returns_403(club, login, game_master, character):
    _set(character, xp=6500, level=4)
    client = login(game_master)
    resp = client.post(
        level_up_url(club, character), {"level": 5, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_dead_character_level_up_403_and_no_button(club, login, player, character):
    _set(character, xp=6500, level=4, died_on="2024-01-01")
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Level up to" not in content
    client = login(player)
    resp = client.post(
        level_up_url(club, character), {"level": 5, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_archived_character_level_up_403_and_no_button(club, login, player, character):
    _set(character, xp=6500, level=4, archived_at="2024-01-01T00:00:00Z")
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Level up to" not in content
    client = login(player)
    resp = client.post(
        level_up_url(club, character), {"level": 5, "next": detail_url(club, character)}
    )
    assert resp.status_code == 403


def test_max_level_can_adjust_xp(club, login, player, character):
    _set(character, xp=355000, level=20)
    content = login(player).get(detail_url(club, character)).content.decode()
    assert "Max level" in content
    assert "Adjust XP" in content
    assert "Level up to" not in content


@pytest.mark.django_db
@pytest.mark.story("U990")
def test_non_digit_level_says_what_to_do(club, login, player, character):
    client = login(player)
    resp = client.post(
        level_up_url(club, character), {"level": "abc", "next": detail_url(club, character)}
    )
    assert resp.status_code == 302
    resp2 = client.get(resp.url)
    messages = [m.message for m in resp2.context["messages"]]
    assert "That level did not work. Open your sheet again and try once more." in messages


@pytest.mark.story("U1079")
def test_level_up_goes_to_the_first_open_step(club, login, player, character):
    owner = hp_factories.member_of(character)
    fighter = hp_factories.hand_fighter(club, owner, level=4, max_hp=30)
    _set(fighter, xp=6500)
    client = login(player)
    resp = client.post(level_up_url(club, fighter), {"level": 5, "next": detail_url(club, fighter)})
    assert resp.url == reverse("character_build:hit_points", args=[club.slug, fighter.pk])
    page = client.get(resp.url).content.decode()
    assert "Step 1 of 1: Hit points" in page
