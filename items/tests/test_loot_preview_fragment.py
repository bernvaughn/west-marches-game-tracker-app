"""The loot preview fragment and the helper that marks which items have a preview."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from items.containers import containers_with_preview, loot_preview
from items.tests.factories import _get_or_create_item, add_slot, make_coin_bag, make_container

pytestmark = pytest.mark.story("U981")


def _url(club, item):
    return reverse("items:loot_preview", args=[club.slug, item.pk])


@pytest.fixture
def secret_pack(club):
    pack = make_container(club, name="Secret Pack")
    add_slot(pack, [_get_or_create_item(club, "Hidden Gem")], unknown=True)
    add_slot(pack, [_get_or_create_item(club, "Open Rope")], unknown=False)
    return pack


@pytest.mark.django_db
def test_helper_matches_loot_preview(club, item):
    full = make_container(club, name="Full")
    add_slot(full, [_get_or_create_item(club, "Rope")])
    coins = make_coin_bag(club)
    empty = make_container(club, name="Empty")
    no_options = make_container(club, name="No options")
    add_slot(no_options, [])
    items = [full, coins, empty, no_options, item]
    found = containers_with_preview(items)
    for each in items:
        assert (each.pk in found) == bool(loot_preview(each, True)), each.name


@pytest.mark.django_db
def test_helper_uses_one_query_for_many_containers(club, item):
    packs = []
    for i in range(4):
        pack = make_container(club, name=f"Pack {i}")
        add_slot(pack, [_get_or_create_item(club, f"Thing {i}")])
        packs.append(pack)
    with CaptureQueriesContext(connection) as ctx:
        found = containers_with_preview(packs + [item])
    assert len(ctx) == 1
    assert found == {p.pk for p in packs}


@pytest.mark.django_db
def test_helper_runs_no_query_without_containers(item):
    with CaptureQueriesContext(connection) as ctx:
        assert containers_with_preview([item]) == set()
    assert len(ctx) == 0


@pytest.mark.django_db
def test_fragment_masks_unknown_slot_for_player(login, club, player, secret_pack):
    response = login(player).get(_url(club, secret_pack))
    assert response.status_code == 200
    html = response.content.decode()
    assert "???" in html
    assert "Hidden Gem" not in html
    assert "Open Rope" in html


@pytest.mark.django_db
def test_fragment_shows_unknown_slot_to_game_master(login, club, game_master, secret_pack):
    html = login(game_master).get(_url(club, secret_pack)).content.decode()
    assert "Hidden Gem" in html


@pytest.mark.django_db
def test_fragment_404_for_other_club(login, club, other_club, player):
    foreign = make_container(other_club, name="Foreign Pack")
    add_slot(foreign, [_get_or_create_item(other_club, "Thing")])
    assert login(player).get(_url(club, foreign)).status_code == 404


@pytest.mark.django_db
def test_fragment_404_for_plain_item(login, club, player, item):
    assert login(player).get(_url(club, item)).status_code == 404


@pytest.mark.django_db
def test_fragment_retired_follows_details_rule(login, club, player, club_admin, secret_pack):
    secret_pack.retired = True
    secret_pack.save()
    assert login(player).get(_url(club, secret_pack)).status_code == 404
    assert login(club_admin).get(_url(club, secret_pack)).status_code == 200


@pytest.mark.django_db
def test_anonymous_gets_same_answer_as_details_modal(client, club, secret_pack):
    modal = client.get(reverse("items:details_modal", args=[club.slug, secret_pack.pk]))
    fragment = client.get(_url(club, secret_pack))
    assert fragment.status_code == modal.status_code
    assert fragment.headers["Location"].split("?")[0] == modal.headers["Location"].split("?")[0]
