"""Tests for the Openable marker on inventory rows.

The marker shows on an unopened container the character can open now, and
posts to the existing ``characters:open_container`` view. No open logic
changes here.
"""

import pytest
from django.urls import reverse

from items.models import Item
from items.opening import open_container
from items.tests.factories import add_slot, make_coin_bag, make_container
from ledger.services import Line, record

pytestmark = [pytest.mark.story("U863"), pytest.mark.django_db]


def open_url(club, character, item):
    return reverse(
        "characters:open_container",
        kwargs={"club_slug": club.slug, "pk": character.pk, "item_pk": item.pk},
    )


def detail_url(club, character):
    return reverse("characters:detail", kwargs={"club_slug": club.slug, "pk": character.pk})


def award(character, item, quantity=1, actor=None):
    return record(character, "award", [Line(item=item, quantity=quantity)], actor=actor)


def fixed_container(club, name="Pack"):
    container = make_container(club, name=name)
    rope, _ = Item.objects.get_or_create(club=club, name="Rope", defaults={"value_cp": 1})
    add_slot(container, [(rope, 1, 1, 1)], chance_pct=100)
    return container


def sheet(client, club, character):
    return client.get(detail_url(club, character)).content.decode()


def test_unopened_container_shows_openable_marker(login, player, club, character, club_admin):
    container = fixed_container(club)
    award(character, container, actor=club_admin)

    content = sheet(login(player), club, character)

    assert open_url(club, character, container) in content
    assert "Openable" in content
    assert 'class="wm-badge wm-badge--neutral wm-open-pill"' in content


def test_non_container_item_has_no_marker(login, player, club, character, club_admin):
    rope, _ = Item.objects.get_or_create(club=club, name="Rope", defaults={"value_cp": 1})
    award(character, rope, actor=club_admin)

    content = sheet(login(player), club, character)

    assert "Openable" not in content
    assert "wm-open-pill" not in content


def test_unconfigured_container_has_no_marker(login, player, club, character, club_admin):
    container = make_container(club, name="Unconfigured Pack")
    award(character, container, actor=club_admin)

    content = sheet(login(player), club, character)

    assert container.name in content
    assert "wm-open-pill" not in content


def test_coin_bag_with_no_slots_shows_marker(login, player, club, character, club_admin):
    bag = make_coin_bag(club)
    award(character, bag, actor=club_admin)

    assert "wm-open-pill" in sheet(login(player), club, character)


def test_used_up_container_has_no_marker(login, player, club, character, club_admin):
    container = fixed_container(club)
    award(character, container, actor=club_admin)
    open_container(character, container, club_admin)

    content = sheet(login(player), club, character)

    assert "Openable" not in content
    assert "wm-open-pill" not in content


def test_dead_character_has_no_marker(login, player, club, character, club_admin):
    character.died_on = "2026-01-01"
    character.save()
    container = fixed_container(club)
    award(character, container, actor=club_admin)

    content = sheet(login(player), club, character)

    assert "Openable" not in content


def test_archived_character_has_no_marker(login, player, club, character, club_admin):
    from django.utils import timezone

    character.archived_at = timezone.now()
    character.save()
    container = fixed_container(club)
    award(character, container, actor=club_admin)

    content = sheet(login(player), club, character)

    assert "Openable" not in content


def test_locked_inventory_has_no_marker(
    login, player, club, locked_character, diplomats_pack, club_admin
):
    award(locked_character, diplomats_pack, actor=club_admin)

    content = sheet(login(player), club, locked_character)

    assert "Openable" not in content


def test_other_player_sees_no_marker(login, player, other_player, club, character, club_admin):
    container = fixed_container(club)
    award(character, container, actor=club_admin)

    content = sheet(login(other_player), club, character)

    assert "Openable" not in content


def test_posting_the_marker_shows_the_result_modal(login, player, club, character, club_admin):
    """Tapping the marker posts to the existing open flow and shows the modal."""
    container = fixed_container(club)
    award(character, container, actor=club_admin)
    url = open_url(club, character, container)

    c = login(player)
    r = c.post(url, HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    content = r.content.decode()
    assert "data-wm-reveal" in content
    assert r["HX-Trigger"] == "containerOpened"
