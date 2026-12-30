"""A guest GM splits a shared parcel and picks a one-time parcel. A GM approves it."""

from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from ledger.coins import UNITS, display_parts
from ledger.models import LedgerLine, LootParcel, LootParcelLine
from map.models import HexMap, Location, LocationCredit, Tile
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
    TableUpdate,
)
from play_sessions.table_updates import PayloadError, taken_parcels, validate_payload
from play_sessions.tables import table_link
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2369")]
User = get_user_model()


@pytest.fixture
def session(club):
    return PlaySession.objects.create(
        club=club,
        title="Raid",
        starts_at=datetime(2024, 6, 1, 18, 0, tzinfo=UTC),
        ends_at=datetime(2024, 6, 1, 22, 0, tzinfo=UTC),
    )


@pytest.fixture
def guest(club):
    user = User.objects.create_user("guest@example.com", password="pw", display_name="Guest")
    Membership.objects.create(user=user, club=club)
    return user


@pytest.fixture
def table(session, guest):
    return SessionTable.objects.create(session=session, name="Cellar", gm=guest, gm_is_guest=True)


@pytest.fixture
def cast(club, session, table, player, other_player):
    out = []
    for user, names in ((player, ("Aria", "Bo")), (other_player, ("Cy", "Di"))):
        member = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=member, answer="yes")
        for name in names:
            char = Character.objects.create(club=club, owner=member, name=name)
            SessionAttendance.objects.create(
                session=session, character=char, played=True, table=table
            )
            out.append(char)
    return out


@pytest.fixture
def gwen(club, session, table, guest):
    member = Membership.objects.get(user=guest, club=club)
    char = Character.objects.create(club=club, owner=member, name="Gwen")
    SessionAttendance.objects.create(session=session, character=char, played=True, table=table)
    return char


@pytest.fixture
def sword(club):
    return Item.objects.create(club=club, name="Sword", value_cp=100)


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=1)


@pytest.fixture
def hoard(club, sword, torch):
    parcel = LootParcel.objects.create(club=club, name="Hoard", coins=1000, kind="shared")
    LootParcelLine.objects.create(parcel=parcel, item=sword, quantity=1)
    LootParcelLine.objects.create(parcel=parcel, item=torch, quantity=10)
    return parcel


@pytest.fixture
def relic(club):
    return LootParcel.objects.create(club=club, name="Relic", coins=7, kind="each", one_time=True)


@pytest.fixture
def vault(club, sword):
    """A one-time shared parcel."""
    parcel = LootParcel.objects.create(
        club=club, name="Vault", coins=100, kind="shared", one_time=True
    )
    LootParcelLine.objects.create(parcel=parcel, item=sword, quantity=1)
    return parcel


def shares_for(parcel, aria, bo, **extra):
    return {
        "parcel_id": parcel.pk,
        "shares": [
            {
                "character_id": aria.pk,
                "coins_cp": 400,
                "items": [{"item_id": i, "quantity": 1} for i in extra.get("aria_items", [])],
            },
            {
                "character_id": bo.pk,
                "coins_cp": 300,
                "items": [{"item_id": extra["torch"], "quantity": 4}],
            },
        ],
    }


def make_payload(cast, *splits, **extra):
    return {
        "played": [c.pk for c in cast],
        "characters": [],
        "recap": "Won.",
        "splits": list(splits),
        **extra,
    }


def make_update(table, guest, payload):
    return TableUpdate.objects.create(
        table=table, source=TableUpdate.Source.GUEST, proposed_by=guest, payload=payload
    )


def review_url(club, update):
    return reverse(
        "play_sessions:table_update", args=[club.slug, update.table.session_id, update.pk]
    )


def review_post(chars, update, *, action="approve", splits=(), parcel="", extra=None, tok="t1"):
    data = {"action": action, "once_token": tok, "recap": "Won.", "parcel": str(parcel)}
    data["splits"] = [str(s) for s in splits]
    for char in chars:
        data[f"c{char.pk}-played"] = "on"
        data[f"items_{char.pk}-TOTAL_FORMS"] = "0"
        data[f"items_{char.pk}-INITIAL_FORMS"] = "0"
        data[f"items_{char.pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{char.pk}-MAX_NUM_FORMS"] = "20"
    data.update(extra or {})
    return data


def split_fields(parcel, char, **by_key):
    prefix = f"split-{parcel.pk}-c{char.pk}"
    if "coins" in by_key:
        for unit, part in zip(UNITS, display_parts(by_key.pop("coins")), strict=True):
            by_key[f"cp_{unit}"] = part
    return {f"{prefix}-{key}": str(n) for key, n in by_key.items()}


def line_key(parcel, item):
    return f"l{parcel.lines.get(item=item).pk}"


def given(char):
    out = {}
    for line in LedgerLine.objects.filter(entry__character=char).select_related("item"):
        if line.item_id:
            out[line.item.name] = out.get(line.item.name, 0) + line.quantity
        elif line.coins:
            out["coins"] = out.get("coins", 0) + line.coins
    return out


def errors_of(payload, table, user):
    with pytest.raises(PayloadError) as info:
        validate_payload(payload, table, user)
    return info.value.errors


@pytest.fixture
def den(club):
    tile = Tile.objects.create(map=HexMap.objects.create(club=club, name="Map"), q=1, r=1)
    return Location.objects.create(tile=tile, name="Wolf Den")


@pytest.mark.story("U2384")
def test_guest_proposes_location_and_split_for_approval(
    login, club, table, guest, cast, den, club_admin
):
    cache = LootParcel.objects.create(
        club=club, location=den, name="Wolf den cache", coins=100, kind="shared"
    )
    url = table_link("wrapup", table)
    client = login(guest)
    data = review_post(cast, None, extra={"locations": [den.pk], "credit_kind": "explored"})
    data.pop("action")
    resp = client.post(url, {**data, "split_use": cache.pk})
    assert resp.context["form"]["locations"].value() == [str(den.pk)]
    assert resp.context["form"].split_parcels == [cache]
    data["splits"] = [cache.pk]
    data.update(split_fields(cache, cast[0], coins=60))
    data.update(split_fields(cache, cast[1], coins=40))
    assert client.post(url, data).status_code == 302
    update = TableUpdate.objects.get()
    assert update.payload["locations"] == [den.pk]
    assert update.payload["credit_kind"] == "explored"
    assert update.payload["splits"][0]["parcel_id"] == cache.pk
    assert not den.credits.exists()
    assert not given(cast[0])

    client = login(club_admin)
    review = review_url(club, update)
    resp = client.get(review)
    assert "Wolf Den (Explored)" in resp.content.decode()
    assert "From Wolf den cache: 6 sp" in resp.content.decode()
    form = resp.context["form"]
    assert form["locations"].value() == [den.pk]
    assert form["credit_kind"].value() == "explored"
    assert client.post(review, {**data, "action": "approve", "once_token": "gm"}).status_code == 302
    assert set(den.credits.get(kind="explored").characters.all()) == set(cast)
    assert given(cast[0]) == {"coins": 60}
    assert given(cast[1]) == {"coins": 40}


@pytest.mark.story("U2384")
@pytest.mark.parametrize("action", ["send_back", "reject"])
def test_location_waits_for_approval(login, club, table, guest, cast, den, club_admin, action):
    payload = validate_payload(make_payload(cast, locations=[den.pk]), table, guest)
    update = make_update(table, guest, payload)
    data = review_post(cast, update, action=action, extra={"note": "Check the route."})
    assert login(club_admin).post(review_url(club, update), data).status_code == 302
    update.refresh_from_db()
    assert update.status == (
        TableUpdate.Status.RETURNED if action == "send_back" else TableUpdate.Status.REJECTED
    )
    assert not LocationCredit.objects.exists()
    if action == "send_back":
        form = login(guest).get(table_link("wrapup", table)).context["form"]
        assert form["locations"].value() == [den.pk]
        assert form["credit_kind"].value() == "discovered"


@pytest.mark.story("U2384")
@pytest.mark.parametrize("locations", [None, "1", [True], [1.5]])
def test_invalid_location_list(table, guest, cast, locations):
    assert "locations" in errors_of(make_payload(cast, locations=locations), table, guest)[0]


@pytest.mark.story("U2384")
def test_map_off_hides_guest_locations_and_refuses_credit(
    login, club, guest, cast, table, den, club_features_off
):
    club_features_off(club, "map")
    page = login(guest).get(table_link("wrapup", table))
    assert "Locations to credit" not in page.content.decode()
    errors = errors_of(make_payload(cast, locations=[den.pk]), table, guest)
    assert "map is off" in errors[0]


# --- the guest sends ---------------------------------------------------------------------


def test_guest_sends_a_split_and_nothing_is_given_yet(
    login, club, session, table, guest, cast, gwen, vault, sword
):
    everyone = [*cast, gwen]
    base = reverse("play_sessions:wrapup", args=[club.slug, session.pk]) + f"?table={table.pk}"
    data = {"once_token": "g1", "recap": "Won.", "splits": [str(vault.pk)]}
    data["split_leftovers_ok"] = "1"
    for char in everyone:
        data[f"c{char.pk}-played"] = "on"
        data[f"items_{char.pk}-TOTAL_FORMS"] = "0"
        data[f"items_{char.pk}-INITIAL_FORMS"] = "0"
        data[f"items_{char.pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{char.pk}-MAX_NUM_FORMS"] = "20"
    data.update(split_fields(vault, cast[0], coins=60, **{line_key(vault, sword): 1}))
    data.update(split_fields(vault, cast[1], coins=40))
    resp = login(guest).post(base, data)
    assert resp.status_code == 302
    update = TableUpdate.objects.get()
    assert update.payload["splits"] == [
        {
            "parcel_id": vault.pk,
            "shares": [
                {
                    "character_id": cast[0].pk,
                    "coins_cp": 60,
                    "items": [{"item_id": sword.pk, "quantity": 1}],
                },
                {"character_id": cast[1].pk, "coins_cp": 40, "items": []},
            ],
        }
    ]
    assert "parcels" not in update.payload
    assert all(line["character_id"] != gwen.pk for line in update.payload["characters"])
    vault.refresh_from_db()
    assert vault.given_out_wrapup is None
    assert not LedgerLine.objects.exists()


def test_guest_sees_one_time_and_shared_parcels(
    login, club, session, table, guest, cast, relic, hoard
):
    base = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    resp = login(guest).get(base, {"table": table.pk, "parcel": relic.pk, "split": hoard.pk})
    assert resp.status_code == 200
    assert resp.context["selected_parcel"] == relic
    assert resp.context["form"].split_blocks[0].parcel == hoard
    assert "Relic" in [p.name for p in resp.context["parcels"]]


def test_guest_picks_a_one_time_parcel(login, club, session, table, guest, cast, relic):
    base = reverse("play_sessions:wrapup", args=[club.slug, session.pk]) + f"?table={table.pk}"
    data = {"once_token": "g2", "recap": "", "parcel": str(relic.pk)}
    for char in cast:
        data[f"c{char.pk}-played"] = "on"
        data[f"c{char.pk}-coins_0"] = ""
        data[f"items_{char.pk}-TOTAL_FORMS"] = "0"
        data[f"items_{char.pk}-INITIAL_FORMS"] = "0"
        data[f"items_{char.pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{char.pk}-MAX_NUM_FORMS"] = "20"
    assert login(guest).post(base, data).status_code == 302
    update = TableUpdate.objects.get()
    assert update.payload["parcels"] == [relic.pk]
    relic.refresh_from_db()
    assert relic.given_out_wrapup is None


# --- validation --------------------------------------------------------------------------


def test_over_the_total_is_refused(table, guest, cast, hoard, torch):
    entry = shares_for(hoard, cast[0], cast[1], torch=torch.pk)
    entry["shares"][1]["items"][0]["quantity"] = 11
    assert "gave out more Torch" in errors_of(make_payload(cast, entry), table, guest)[0]
    entry["shares"][1]["items"][0]["quantity"] = 4
    entry["shares"][0]["coins_cp"] = 1001
    assert "gave out more coins" in errors_of(make_payload(cast, entry), table, guest)[0]


def test_a_split_that_fits_is_accepted(table, guest, cast, hoard, torch):
    entry = shares_for(hoard, cast[0], cast[1], torch=torch.pk)
    assert validate_payload(make_payload(cast, entry), table, guest)["splits"] == [entry]


def test_a_character_who_did_not_play_is_refused(table, guest, cast, hoard, torch, club, player):
    member = Membership.objects.get(user=player, club=club)
    other = Character.objects.create(club=club, owner=member, name="Zed")
    entry = shares_for(hoard, other, cast[1], torch=torch.pk)
    assert any("not in played" in e for e in errors_of(make_payload(cast, entry), table, guest))


def test_the_guest_gms_own_character_gets_no_share(table, guest, cast, gwen, hoard, torch):
    entry = shares_for(hoard, gwen, cast[1], torch=torch.pk)
    payload = make_payload([*cast, gwen], entry)
    assert any("your own character" in e for e in errors_of(payload, table, guest))


def test_an_item_not_in_the_parcel_is_refused(table, guest, cast, hoard, torch, item):
    entry = shares_for(hoard, cast[0], cast[1], torch=torch.pk)
    entry["shares"][0]["items"] = [{"item_id": item.pk, "quantity": 1}]
    assert any("is not in Hoard" in e for e in errors_of(make_payload(cast, entry), table, guest))


def test_a_parcel_already_given_out_is_refused(table, guest, cast, vault, session):
    vault.given_out_wrapup = SessionWrapup.objects.create(session=session, created_by=guest)
    vault.save()
    entry = {"parcel_id": vault.pk, "shares": [{"character_id": cast[0].pk, "coins_cp": 5}]}
    assert "Vault was already given out." in errors_of(make_payload(cast, entry), table, guest)


def test_an_each_parcel_cannot_be_split(table, guest, cast, relic):
    entry = {"parcel_id": relic.pk, "shares": []}
    assert "not a parcel of this club" in errors_of(make_payload(cast, entry), table, guest)[0]


def test_a_one_time_pick_must_be_a_one_time_each_parcel(table, guest, cast, hoard, other_club):
    foreign = LootParcel.objects.create(
        club=other_club, name="Foreign", coins=5, kind="each", one_time=True
    )
    payload = {"played": [cast[0].pk], "characters": [], "parcels": [hoard.pk, foreign.pk]}
    assert len(errors_of(payload, table, guest)) == 2


def test_an_old_payload_still_validates(table, guest, cast):
    payload = {"played": [cast[0].pk], "characters": [], "recap": ""}
    assert validate_payload(payload, table, guest) == {**payload, "recap": ""}


# --- the review --------------------------------------------------------------------------


@pytest.fixture
def update(table, guest, cast, hoard, torch):
    entry = shares_for(hoard, cast[0], cast[1], torch=torch.pk)
    return make_update(table, guest, validate_payload(make_payload(cast, entry), table, guest))


def test_review_summary_names_the_parcel_and_the_leftover(login, club_admin, club, update, cast):
    resp = login(club_admin).get(review_url(club, update))
    html = resp.content.decode()
    assert "From Hoard: 4 gp" in html
    assert "From Hoard: 4 Torch, 3 gp" in html
    assert "Unassigned from Hoard: 1 Sword, 6 Torch, 3 gp" in html


def test_approve_gives_each_character_the_stated_share(
    login, club_admin, club, update, cast, hoard, torch
):
    data = review_post(cast, update, splits=[hoard.pk])
    data.update(split_fields(hoard, cast[0], coins=400))
    data.update(split_fields(hoard, cast[1], coins=300, **{line_key(hoard, torch): 4}))
    resp = login(club_admin).post(review_url(club, update), data)
    assert resp.status_code == 302
    update.refresh_from_db()
    assert update.status == TableUpdate.Status.APPLIED
    assert given(cast[0]) == {"coins": 400}
    assert given(cast[1]) == {"coins": 300, "Torch": 4}
    assert given(cast[2]) == {}


def test_the_reviewer_changes_the_split(login, club_admin, club, update, cast, hoard, torch):
    page = login(club_admin).get(review_url(club, update))
    assert f'name="split-{hoard.pk}-c{cast[0].pk}-cp_gp"' in page.content.decode()
    data = review_post(cast, update, splits=[hoard.pk])
    data.update(split_fields(hoard, cast[0], coins=250))
    data.update(split_fields(hoard, cast[2], coins=750))
    login(club_admin).post(review_url(club, update), data)
    assert given(cast[0]) == {"coins": 250}
    assert given(cast[2]) == {"coins": 750}
    assert given(cast[1]) == {}


def test_approve_gives_out_a_one_time_parcel(
    login, club_admin, club, table, guest, cast, vault, sword
):
    entry = {"parcel_id": vault.pk, "shares": [{"character_id": cast[0].pk, "coins_cp": 100}]}
    update = make_update(table, guest, validate_payload(make_payload(cast, entry), table, guest))
    data = review_post(cast, update, splits=[vault.pk])
    data.update(split_fields(vault, cast[0], coins=100))
    assert login(club_admin).post(review_url(club, update), data).status_code == 302
    vault.refresh_from_db()
    assert vault.given_out_wrapup == SessionWrapup.objects.get()
    assert given(cast[0]) == {"coins": 100}


def test_approve_gives_out_the_picked_one_time_parcel(
    login, club_admin, club, table, guest, cast, relic
):
    payload = {"played": [c.pk for c in cast], "characters": [], "parcels": [relic.pk]}
    update = make_update(table, guest, validate_payload(payload, table, guest))
    page = login(club_admin).get(review_url(club, update))
    assert f'value="{relic.pk}"' in page.content.decode()
    data = review_post(cast, update, parcel=relic.pk)
    assert login(club_admin).post(review_url(club, update), data).status_code == 302
    relic.refresh_from_db()
    assert relic.given_out_wrapup == SessionWrapup.objects.get()


def test_send_back_and_reject_leave_the_parcel_available(
    login, club_admin, club, table, guest, cast, vault
):
    entry = {"parcel_id": vault.pk, "shares": [{"character_id": cast[0].pk, "coins_cp": 100}]}
    payload = validate_payload(make_payload(cast, entry), table, guest)
    back = make_update(table, guest, payload)
    client = login(club_admin)
    data = review_post(cast, back, action="send_back", extra={"note": "Fix it"})
    assert client.post(review_url(club, back), data).status_code == 302
    back.refresh_from_db()
    assert back.status == TableUpdate.Status.RETURNED
    vault.refresh_from_db()
    assert vault.given_out_wrapup is None
    page = login(guest).get(
        reverse("play_sessions:wrapup", args=[club.slug, table.session_id]) + f"?table={table.pk}"
    )
    form = page.context["form"]
    assert [b.parcel for b in form.split_blocks] == [vault]
    values = {
        inp["piece"].key: inp["bound"].value()
        for row in form.rows
        if row.character.pk == cast[0].pk
        for group in row.split_groups
        for inp in group["inputs"]
    }
    assert values["coins"] == 100
    rejected = make_update(table, guest, payload)
    data = review_post(cast, rejected, action="reject", tok="t2")
    assert client.post(review_url(club, rejected), data).status_code == 302
    rejected.refresh_from_db()
    assert rejected.status == TableUpdate.Status.REJECTED
    vault.refresh_from_db()
    assert vault.given_out_wrapup is None
    assert not LedgerLine.objects.exists()


def test_a_parcel_taken_by_another_table_refuses_approval(
    login, club_admin, club, session, table, guest, cast, vault
):
    entry = {"parcel_id": vault.pk, "shares": [{"character_id": cast[0].pk, "coins_cp": 100}]}
    update = make_update(table, guest, validate_payload(make_payload(cast, entry), table, guest))
    vault.given_out_wrapup = SessionWrapup.objects.create(session=session, created_by=guest)
    vault.save()
    assert taken_parcels(update.payload, club) == ["Vault"]
    client = login(club_admin)
    assert "already used by another table" in client.get(review_url(club, update)).content.decode()
    data = review_post(cast, update, splits=[vault.pk])
    data.update(split_fields(vault, cast[0], coins=100))
    resp = client.post(review_url(club, update), data)
    assert resp.status_code == 200
    assert "Vault was already used by another table" in resp.content.decode()
    update.refresh_from_db()
    assert update.status == TableUpdate.Status.PENDING
    assert not LedgerLine.objects.exists()
    back = review_post(cast, update, action="send_back", extra={"note": "Pick again"}, tok="t3")
    assert client.post(review_url(club, update), back).status_code == 302
    update.refresh_from_db()
    assert update.status == TableUpdate.Status.RETURNED


def test_an_old_update_shows_and_approves(login, club_admin, club, table, guest, cast):
    payload = {
        "played": [cast[0].pk],
        "characters": [{"character_id": cast[0].pk, "xp": 50}],
        "recap": "",
    }
    update = make_update(table, guest, payload)
    client = login(club_admin)
    assert client.get(review_url(club, update)).status_code == 200
    data = review_post(cast, update, extra={f"c{cast[0].pk}-xp": "50"})
    for char in cast[1:]:
        del data[f"c{char.pk}-played"]
    assert client.post(review_url(club, update), data).status_code == 302
    update.refresh_from_db()
    assert update.status == TableUpdate.Status.APPLIED


@pytest.mark.story("U2383")
def test_xp_before_a_parcel_has_no_trailing_comma(login, club_admin, club, update, cast):
    update.payload["characters"] = [{"character_id": cast[0].pk, "xp": 80}]
    update.save()
    html = login(club_admin).get(review_url(club, update)).content.decode()
    assert "+80 XP<br>" in "".join(line.strip() for line in html.splitlines())
    assert "From Hoard: 4 gp" in html
    assert "400 cp" not in html
