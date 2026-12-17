"""Bulk award loads a container's loot when a row picks it (story U567)."""

import pytest
from django.urls import reverse

from items.models import Item
from items.tests.factories import add_slot, make_container

pytestmark = [pytest.mark.django_db, pytest.mark.story("U567")]


def bulk_award_url(club):
    return reverse("characters:bulk_award", args=[club.slug])


def loot_url(club, item_pk):
    return reverse("characters:bulk_award_loot", args=[club.slug, item_pk])


def test_page_does_not_grow_with_container_loot(login, club, game_master, character):
    """Page does not embed loot preview templates regardless of container slots."""
    # Create 5 containers
    containers = []
    for i in range(5):
        c = make_container(club, name=f"Container {i}")
        containers.append(c)

    client = login(game_master)

    # GET with containers only
    resp1 = client.get(bulk_award_url(club))
    assert resp1.status_code == 200
    body1 = resp1.content.decode()
    assert "loot-preview-" not in body1
    assert "wm-loot-preview" not in body1

    # Add 4 slots with options to each container
    for c in containers:
        for j in range(4):
            item = Item.objects.create(club=club, name=f"Option {c.pk}-{j}", value_cp=100)
            add_slot(c, [(item, 1, 1, 1)], chance_pct=100, position=j)

    # GET again - should still have no embedded loot previews
    resp2 = client.get(bulk_award_url(club))
    assert resp2.status_code == 200
    body2 = resp2.content.decode()
    assert "loot-preview-" not in body2
    assert "wm-loot-preview" not in body2

    # The page should still render correctly (has preview slots)
    assert body2.count('class="col-12 wm-loot-slot"') == 3


def test_fragment_returns_preview(login, club, game_master, diplomats_pack):
    """GET bulk_award_loot returns the preview fragment."""
    client = login(game_master)
    resp = client.get(loot_url(club, diplomats_pack.pk))
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "wm-loot-preview" in body
    assert "Fine clothes" in body
    assert "Sealed letter" in body
    # It's a fragment, not a full HTML page
    assert "<html" not in body


def test_fragment_404_other_club(login, club, other_club, game_master, make_container):
    """GET for another club's container returns 404."""
    other_container = make_container(other_club, name="Other Container")
    client = login(game_master)
    resp = client.get(loot_url(club, other_container.pk))
    assert resp.status_code == 404


def test_fragment_404_non_container(login, club, game_master, item):
    """GET for a non-container item returns 404."""
    client = login(game_master)
    resp = client.get(loot_url(club, item.pk))
    assert resp.status_code == 404


def test_fragment_404_missing_pk(login, club, game_master):
    """GET for a missing pk returns 404."""
    client = login(game_master)
    resp = client.get(loot_url(club, 999999))
    assert resp.status_code == 404


def test_access_player_forbidden(login, club, player, diplomats_pack):
    """Player gets 403."""
    client = login(player)
    resp = client.get(loot_url(club, diplomats_pack.pk))
    assert resp.status_code == 403


def test_access_anonymous_redirect(club, diplomats_pack):
    """Anonymous user does not get 200 (redirects to login)."""
    from django.test import Client

    anon = Client()
    resp = anon.get(loot_url(club, diplomats_pack.pk))
    assert resp.status_code != 200


def test_access_post_returns_405(login, club, game_master, diplomats_pack):
    """POST gives 405."""
    client = login(game_master)
    resp = client.post(loot_url(club, diplomats_pack.pk), {})
    assert resp.status_code == 405


def test_validation_error_keeps_preview(login, club, game_master, character, diplomats_pack, item):
    """Validation error keeps the preview for picked container."""
    client = login(game_master)
    # POST with diplomats_pack picked in row 0 and invalid quantity "abc"
    pk = character.pk
    payload = {
        "characters": [pk],
        "note": "Party award",
        "date": "2025-01-15",
        f"award_{pk}-coins_pp": "",
        f"award_{pk}-coins_gp": "",
        f"award_{pk}-coins_sp": "",
        f"award_{pk}-coins_cp": "",
        f"items_{pk}-TOTAL_FORMS": "3",
        f"items_{pk}-INITIAL_FORMS": "0",
        f"items_{pk}-MIN_NUM_FORMS": "0",
        f"items_{pk}-MAX_NUM_FORMS": "3",
        f"items_{pk}-0-item_id": str(diplomats_pack.pk),
        f"items_{pk}-0-quantity": "abc",  # invalid quantity
    }
    resp = client.post(bulk_award_url(club), payload)
    assert resp.status_code == 400
    body = resp.content.decode()

    # Picker still holds the pick
    assert f'name="items_{pk}-0-item_id"' in body
    assert f'value="{diplomats_pack.pk}"' in body

    # Row's slot contains "Fine clothes" and is not hidden
    assert "Fine clothes" in body
    assert 'class="col-12 wm-loot-slot"' in body  # slot present without hidden

    # Non-container pick with valid quantity: form is valid and redirects (302)
    # but we can test the GET page with a non-container item_id in the query
    # to verify the slot is hidden. Instead, test that on a validation error
    # with a non-container item picked, the slot is hidden.
    # We need a different validation error - use bad coins.
    payload2 = {
        "characters": [pk],
        "note": "Party award",
        "date": "2025-01-15",
        f"award_{pk}-coins_pp": "not-a-number",  # invalid coins
        f"award_{pk}-coins_gp": "",
        f"award_{pk}-coins_sp": "",
        f"award_{pk}-coins_cp": "",
        f"items_{pk}-TOTAL_FORMS": "3",
        f"items_{pk}-INITIAL_FORMS": "0",
        f"items_{pk}-MIN_NUM_FORMS": "0",
        f"items_{pk}-MAX_NUM_FORMS": "3",
        f"items_{pk}-0-item_id": str(item.pk),
        f"items_{pk}-0-quantity": "1",
    }
    resp2 = client.post(bulk_award_url(club), payload2)
    assert resp2.status_code == 400
    body2 = resp2.content.decode()
    # Should have a hidden empty slot (since item is not a container)
    assert 'class="col-12 wm-loot-slot" hidden' in body2
