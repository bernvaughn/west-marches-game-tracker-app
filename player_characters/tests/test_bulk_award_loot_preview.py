import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

pytestmark = [
    pytest.mark.django_db,
    pytest.mark.story("U567"),
]


def _page(client, club):
    return client.get(reverse("characters:bulk_award", args=[club.slug]))


def _loot_url(club, pk):
    return reverse("characters:bulk_award_loot", args=[club.slug, pk])


def test_page_has_no_embedded_previews(login, club, game_master, character, diplomats_pack):
    body = _page(login(game_master), club).content.decode()
    assert "loot-preview-" not in body
    assert "wm-loot-preview" not in body
    assert "Fine clothes" not in body


def test_fragment_returns_preview(login, club, game_master, diplomats_pack):
    resp = login(game_master).get(_loot_url(club, diplomats_pack.pk))
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "wm-loot-preview" in body
    assert "Fine clothes" in body
    assert "Sealed letter" in body
    assert "<html" not in body


def test_other_club_item_is_404(login, club, game_master, other_club, diplomats_pack):
    diplomats_pack.club = other_club
    diplomats_pack.save()
    assert login(game_master).get(_loot_url(club, diplomats_pack.pk)).status_code == 404


def test_non_container_is_404(login, club, game_master, item):
    assert login(game_master).get(_loot_url(club, item.pk)).status_code == 404


def test_missing_item_is_404(login, club, game_master):
    assert login(game_master).get(_loot_url(club, 999999)).status_code == 404


def test_player_is_refused(login, club, player, diplomats_pack):
    assert login(player).get(_loot_url(club, diplomats_pack.pk)).status_code == 403


def test_anonymous_is_refused(client, club, diplomats_pack):
    assert client.get(_loot_url(club, diplomats_pack.pk)).status_code != 200


def test_post_is_not_allowed(login, club, game_master, diplomats_pack):
    assert login(game_master).post(_loot_url(club, diplomats_pack.pk)).status_code == 405


def test_page_query_count_is_stable(login, club, game_master, character, diplomats_pack):
    client = login(game_master)
    _page(client, club)
    with CaptureQueriesContext(connection) as ctx:
        resp = _page(client, club)
    assert resp.status_code == 200
    assert "loot-preview-" not in resp.content.decode()
    assert len(ctx) < 60


def test_validation_error_keeps_preview(login, club, game_master, character, diplomats_pack):
    pk = character.pk
    resp = login(game_master).post(
        reverse("characters:bulk_award", args=[club.slug]),
        {
            "characters": [str(pk)],
            "date": "2024-01-01",
            f"items_{pk}-TOTAL_FORMS": "1",
            f"items_{pk}-INITIAL_FORMS": "0",
            f"items_{pk}-MIN_NUM_FORMS": "0",
            f"items_{pk}-MAX_NUM_FORMS": "1",
            f"items_{pk}-0-item": str(diplomats_pack.pk),
            f"items_{pk}-0-item_id": str(diplomats_pack.pk),
            f"items_{pk}-0-quantity": "abc",
            f"items_{pk}-0-value_override": "",
        },
    )
    body = resp.content.decode()
    assert resp.status_code == 400
    assert "Fine clothes" in body
    assert 'class="col-12 wm-loot-slot">' in body
