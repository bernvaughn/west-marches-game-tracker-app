import pytest
from django.utils import timezone

from agent_access.change_kinds import ChangeInvalid, ChangeNotUndoable, get
from agent_access.services.changes import approve, propose, undo
from agent_access.tokens import create_token
from ledger.models import LootParcel
from ledger.parcels import DUPLICATE_ITEM, DUPLICATE_NAME, MAX_LINES, NOT_EMPTY
from map.models import HexMap, Location
from play_sessions.models import PlaySession, SessionWrapup

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2374")]


@pytest.fixture
def second_item(club):
    return club.items.create(name="Torch")


@pytest.fixture
def parcel(club):
    return LootParcel.objects.create(club=club, name="Cache", coins=5)


@pytest.mark.parametrize("role", ["game_master", "club_admin", "player"])
@pytest.mark.parametrize("kind", ["parcel_create", "parcel_update"])
def test_proposal_permissions(request, role, kind, club, parcel):
    connection, _ = create_token(request.getfixturevalue(role), club, "Parcel agent")
    payload = {"name": "Vault", "coins": 1}
    if kind == "parcel_update":
        payload["parcel_id"] = parcel.pk
    if role == "player":
        with pytest.raises(ChangeInvalid, match="Only a GM's or club admin's connection"):
            propose(connection, kind, payload)
    else:
        change, created = propose(connection, kind, payload)
        assert created and change.status == change.Status.PENDING
        assert change.payload["name"] == "Vault"


def test_create_review_apply_and_undo(gm_connection, club_admin, club, item, second_item):
    conn, _ = gm_connection
    tile = HexMap.objects.create(club=club, name="Hills").tiles.first()
    place = Location.objects.create(tile=tile, name="Tower")
    lines = [{"item_id": item.pk, "quantity": 2}, {"item_id": second_item.pk, "quantity": 1}]
    change, _ = propose(
        conn, "parcel_create", {"name": " Vault ", "lines": lines, "location_id": place.pk}
    )
    rows = {row.label: row.after for row in get(change.kind).diff(change)}
    assert rows == {
        "Name": "Vault",
        "Type": LootParcel.Kind.EACH.label,
        "One-time": "No",
        "Coins": "0 cp",
        "Items": f"2 x {item.name}, 1 x {second_item.name}",
        "Found at": "Hills: Tower",
    }
    approve(change, club_admin)
    created = LootParcel.objects.get(name="Vault")
    assert created.created_by == club_admin
    assert created.location == place
    assert list(created.lines.values("item_id", "quantity")) == lines
    undo(change, club_admin)
    assert not LootParcel.objects.filter(pk=created.pk).exists()


def test_update_replaces_lines_and_restores_snapshot(
    gm_connection, club_admin, parcel, item, second_item
):
    conn, _ = gm_connection
    parcel.lines.create(item=item, quantity=1)
    item.retired = True
    item.save()
    data = {
        "parcel_id": parcel.pk,
        "kind": "shared",
        "one_time": True,
        "coins": 0,
        "lines": [{"item_id": item.pk, "quantity": 2}, {"item_id": second_item.pk, "quantity": 1}],
    }
    change, _ = propose(conn, "parcel_update", data)
    rows = {r.label: (r.before, r.after) for r in get(change.kind).diff(change)}
    assert rows["Coins"] == ("5 cp", "0 cp")
    assert rows["One-time"] == ("No", "Yes")
    approve(change, club_admin)
    parcel.refresh_from_db()
    assert parcel.is_shared and parcel.one_time and parcel.coins == 0
    assert list(parcel.lines.values("item_id", "quantity")) == data["lines"]
    undo(change, club_admin)
    parcel.refresh_from_db()
    assert not parcel.is_shared and not parcel.one_time and parcel.coins == 5
    assert parcel.lines.get().item == item
    assert parcel.lines.get().quantity == 1


def test_update_clears_location_and_preserves_lines(gm_connection, club_admin, parcel, item, club):
    conn, _ = gm_connection
    tile = HexMap.objects.create(club=club, name="Hills").tiles.first()
    parcel.location = Location.objects.create(tile=tile, name="Tower")
    parcel.save()
    line = parcel.lines.create(item=item, quantity=1)
    change, _ = propose(
        conn, "parcel_update", {"parcel_id": parcel.pk, "location_id": None, "coins": 0}
    )
    assert ("Found at", "Hills: Tower", "Not placed") in get(change.kind).diff(change)
    approve(change, club_admin)
    parcel.refresh_from_db()
    assert parcel.location is None and parcel.lines.get() == line
    undo(change, club_admin)
    parcel.refresh_from_db()
    assert parcel.location.name == "Tower"


def test_form_rules(gm_connection, parcel, item):
    conn, _ = gm_connection
    row = {"item_id": item.pk, "quantity": 1}
    for payload, message in [
        ({"name": " CACHE ", "coins": 1}, DUPLICATE_NAME),
        ({"name": "Box", "lines": [row, row]}, DUPLICATE_ITEM),
        ({"name": "Box"}, NOT_EMPTY),
        ({"name": "Box", "lines": [row] * (MAX_LINES + 1)}, str(MAX_LINES)),
    ]:
        with pytest.raises(ChangeInvalid) as error:
            propose(conn, "parcel_create", payload)
        assert message in str(error.value)
    with pytest.raises(ChangeInvalid) as error:
        propose(conn, "parcel_update", {"parcel_id": parcel.pk, "coins": 0})
    assert str(error.value) == NOT_EMPTY


def test_update_requires_a_field_and_rechecks_the_snapshot(gm_connection, club_admin, parcel):
    conn, _ = gm_connection
    with pytest.raises(ChangeInvalid, match="at least one field"):
        propose(conn, "parcel_update", {"parcel_id": parcel.pk})
    change, _ = propose(conn, "parcel_update", {"parcel_id": parcel.pk, "coins": 8})
    parcel.coins = 10
    parcel.save()
    with pytest.raises(ChangeInvalid, match="changed"):
        approve(change, club_admin)
    parcel.refresh_from_db()
    assert parcel.coins == 10


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "a" * 101},
        {"kind": "both"},
        {"one_time": 1},
        {"coins": True},
        {"coins": -1},
        {"coins": 1.2},
        {"lines": None},
        {"location_id": False},
        {"lines": [{"item_id": 1, "quantity": 0}]},
    ],
)
def test_bad_fields(gm_connection, bad):
    with pytest.raises(ChangeInvalid):
        propose(gm_connection[0], "parcel_create", {"name": "Box", "coins": 1, **bad})


def test_scope_and_retirement(gm_connection, item, other_club):
    conn, _ = gm_connection
    tile = HexMap.objects.create(club=other_club, name="Hills").tiles.first()
    place = Location.objects.create(tile=tile, name="Tower")
    item.retired = True
    item.save()
    foreign = other_club.items.create(name="Foreign")
    for obj in [item, foreign]:
        with pytest.raises(ChangeInvalid):
            propose(
                conn,
                "parcel_create",
                {"name": "Box", "lines": [{"item_id": obj.pk, "quantity": 1}]},
            )
    with pytest.raises(ChangeInvalid):
        propose(conn, "parcel_create", {"name": "Box", "coins": 1, "location_id": place.pk})
    other = LootParcel.objects.create(club=other_club, name="Box", coins=2)
    with pytest.raises(ChangeInvalid):
        propose(conn, "parcel_update", {"parcel_id": other.pk, "coins": 1})


def test_pending_create_blocks_create_and_rename(gm_connection, parcel):
    conn, _ = gm_connection
    propose(conn, "parcel_create", {"name": "Vault", "coins": 1})
    with pytest.raises(ChangeInvalid, match="pending"):
        propose(conn, "parcel_create", {"name": "vault", "coins": 1})
    with pytest.raises(ChangeInvalid, match="pending"):
        propose(conn, "parcel_update", {"parcel_id": parcel.pk, "name": "VAULT"})


@pytest.mark.parametrize("kind", ["parcel_create", "parcel_update"])
def test_undo_protects_edits_and_given_out_parcels(gm_connection, club_admin, club, kind, parcel):
    conn, _ = gm_connection
    payload = {"name": "Vault", "coins": 1, "one_time": True}
    if kind == "parcel_update":
        payload["parcel_id"] = parcel.pk
    change, _ = propose(conn, kind, payload)
    approve(change, club_admin)
    target = LootParcel.objects.get(name="Vault")
    target.coins = 2
    target.save()
    with pytest.raises(ChangeNotUndoable, match="changed"):
        undo(change, club_admin)
    target.coins = 1
    session = PlaySession.objects.create(club=club, title="Raid", starts_at=timezone.now())
    target.given_out_wrapup = SessionWrapup.objects.create(session=session, created_by=club_admin)
    target.save()
    with pytest.raises(ChangeNotUndoable, match="Vault was already given out"):
        undo(change, club_admin)
    with pytest.raises(ChangeInvalid, match="Vault was already given out"):
        propose(conn, "parcel_update", {"parcel_id": target.pk, "coins": 3})


def test_apply_rechecks_retirement(gm_connection, club_admin, item, club):
    change, _ = propose(
        gm_connection[0],
        "parcel_create",
        {"name": "Vault", "lines": [{"item_id": item.pk, "quantity": 1}]},
    )
    item.retired = True
    item.save()
    with pytest.raises(ChangeInvalid, match="active item"):
        approve(change, club_admin)
    assert not LootParcel.objects.for_club(club).exists()


def test_undo_protects_later_line_edits(gm_connection, club_admin, parcel, item):
    change, _ = propose(
        gm_connection[0],
        "parcel_update",
        {"parcel_id": parcel.pk, "lines": [{"item_id": item.pk, "quantity": 1}]},
    )
    approve(change, club_admin)
    parcel.lines.update(quantity=3)
    with pytest.raises(ChangeNotUndoable, match="changed"):
        undo(change, club_admin)
    assert parcel.lines.get().quantity == 3


def test_player_validation_reports_role_error(club, player):
    from agent_access.services.validate import validate_proposal

    conn, _ = create_token(player, club, "Parcel agent")
    result = validate_proposal(conn, "parcel_create", {"name": "Vault", "coins": 1})
    assert not result["valid"]
    assert any("Only a GM's or club admin's connection" in error for error in result["errors"])
