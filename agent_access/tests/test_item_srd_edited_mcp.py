"""U879: agent item updates set srd_edited; search_items and get_item return it."""

import pytest

from accounts.models import Membership, User
from agent_access.services import changes
from agent_access.tokens import create_token
from items.models import Item

pytestmark = [pytest.mark.django_db, pytest.mark.story("U879")]


@pytest.fixture
def admin_user(club):
    user = User.objects.create_user("agent-admin@example.com", password="pw", display_name="AA")
    Membership.objects.create(user=user, club=club, is_game_master=True, is_club_admin=True)
    return user


def _approve(admin_user, club, raw):
    connection = create_token(admin_user, club, "Admin agent")[0]
    change, _ = changes.propose(connection, "item_update", raw)
    changes.approve(change, admin_user)


def test_applied_update_sets_flag_only_for_seeded_fields(club, admin_user):
    item = Item.objects.create(club=club, name="Rope", value_cp=100, is_srd=True)
    _approve(admin_user, club, {"name": "Rope", "description": "Hemp"})
    item.refresh_from_db()
    assert not item.srd_edited
    _approve(admin_user, club, {"name": "Rope", "value_cp": 200})
    item.refresh_from_db()
    assert item.srd_edited
    assert item.value_cp == 200


def test_search_items_and_get_item_return_srd_edited(call, gm_connection, club):
    edited = Item.objects.create(
        club=club, name="Editsword", value_cp=1, is_srd=True, srd_edited=True
    )
    plain = Item.objects.create(club=club, name="Plainsword", value_cp=1, is_srd=True)
    err, res = call(gm_connection[1], "search_items", query="sword")
    assert not err
    rows = {r["name"]: r for r in res["structuredContent"]["items"]}
    assert rows["Editsword"]["srd_edited"] is True
    assert rows["Plainsword"]["srd_edited"] is False
    _, res = call(gm_connection[1], "get_item", item_id=edited.pk)
    assert res["structuredContent"]["srd_edited"] is True
    _, res = call(gm_connection[1], "get_item", item_id=plain.pk)
    assert res["structuredContent"]["srd_edited"] is False
