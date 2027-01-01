"""Split a shared parcel between the characters who played at a table wrap-up."""

from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from ledger.coins import UNITS, display_parts
from ledger.models import LedgerLine, LootParcel, LootParcelLine
from ledger.templatetags.coins import coins
from play_sessions.models import (
    PlayerRSVP,
    PlaySession,
    SessionAttendance,
    SessionTable,
    SessionWrapup,
)
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U2368")]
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
def cast(club, session, player, other_player):
    """Four characters who played."""
    out = []
    for user, names in ((player, ("Aria", "Bo")), (other_player, ("Cy", "Di"))):
        m = Membership.objects.get(user=user, club=club)
        PlayerRSVP.objects.create(session=session, member=m, answer="yes")
        for name in names:
            char = Character.objects.create(club=club, owner=m, name=name)
            SessionAttendance.objects.create(session=session, character=char, played=True)
            out.append(char)
    return out


@pytest.fixture
def url(club, session):
    return reverse("play_sessions:wrapup", args=[club.slug, session.pk])


def make_parcel(club, name="Hoard", coins=1003, lines=(), **extra):
    parcel = LootParcel.objects.create(club=club, name=name, coins=coins, kind="shared", **extra)
    for item, qty in lines:
        LootParcelLine.objects.create(parcel=parcel, item=item, quantity=qty)
    return parcel


@pytest.fixture
def sword(club):
    return Item.objects.create(club=club, name="Sword", value_cp=100)


@pytest.fixture
def dagger(club):
    return Item.objects.create(club=club, name="Dagger", value_cp=100)


@pytest.fixture
def torch(club):
    return Item.objects.create(club=club, name="Torch", value_cp=1)


@pytest.fixture
def hoard(club, sword, dagger, torch):
    """Coins, a stack and two single items."""
    return make_parcel(club, lines=[(sword, 1), (dagger, 1), (torch, 10)])


def line_ids(parcel):
    return {line.item.name: f"l{line.pk}" for line in parcel.lines.select_related("item")}


def base(chars, tok="t1", unticked=(), **extra):
    data = {"once_token": tok, "recap": "Won."}
    for c in [*chars, *unticked]:
        if c in chars:
            data[f"c{c.pk}-played"] = "on"
        data[f"items_{c.pk}-TOTAL_FORMS"] = "0"
        data[f"items_{c.pk}-INITIAL_FORMS"] = "0"
        data[f"items_{c.pk}-MIN_NUM_FORMS"] = "0"
        data[f"items_{c.pk}-MAX_NUM_FORMS"] = "20"
    data.update(extra)
    return data


def shares(parcel, char, **by_key):
    prefix = f"split-{parcel.pk}-c{char.pk}"
    if "coins" in by_key:
        for unit, part in zip(UNITS, display_parts(by_key.pop("coins")), strict=True):
            by_key[f"cp_{unit}"] = part
    return {f"{prefix}-{key}": str(n) for key, n in by_key.items()}


def given(char):
    """{'coins': cp, item name: quantity} the character got from ledger lines."""
    out = {}
    for line in LedgerLine.objects.filter(entry__character=char).select_related("item"):
        if line.item_id:
            out[line.item.name] = out.get(line.item.name, 0) + line.quantity
        elif line.coins:
            out["coins"] = out.get("coins", 0) + line.coins
    return out


def test_first_split_is_even_with_remainders_unassigned(login, game_master, url, cast, hoard):
    resp = login(game_master).get(url, {"split": hoard.pk})
    block = resp.context["form"].split_blocks[0]
    assert block.unassigned_text == "1 Sword, 1 Dagger, 2 Torch, 3 cp"
    ids = line_ids(hoard)
    form = resp.context["form"]
    for row in form.rows:
        values = {
            inp["piece"].key: inp["bound"].value() for g in row.split_groups for inp in g["inputs"]
        }
        assert values == {ids["Sword"]: 0, ids["Dagger"]: 0, ids["Torch"]: 2, "coins": 250}
    html = resp.content.decode()
    assert "Unassigned: 1 Sword, 1 Dagger, 2 Torch, 3 cp" in html
    assert "From Hoard" in html


@pytest.mark.story("U2382")
def test_parcel_shares_stay_folded_and_only_invalid_share_opens(
    login, game_master, url, cast, hoard
):
    client = login(game_master)
    response = client.post(url, base(cast, split_do="add", split_add=str(hoard.pk)))
    rows = response.context["form"].rows
    assert len(rows) == len(cast)
    for row in rows:
        assert row.extras_text == "+2 gp 5 sp, 1 item"
        assert not row.starts_open

    data = base(cast, splits=str(hoard.pk))
    for char in cast:
        data.update(shares(hoard, char, coins=250))
    data.update(shares(hoard, cast[0], coins=-1))
    response = client.post(url, data)
    rows = response.context["form"].rows
    assert [row.character for row in rows if row.starts_open] == [cast[0]]


def test_shared_parcels_are_offered_until_added(login, game_master, url, cast, hoard, club):
    make_parcel(club, name="Each", coins=5).__class__.objects.filter(name="Each").update(
        kind="each"
    )
    client = login(game_master)
    resp = client.get(url)
    assert [p.name for p in resp.context["shared_parcels"]] == ["Hoard"]
    resp = client.get(url, {"split": hoard.pk})
    assert resp.context["shared_parcels"] == []


def test_add_remove_and_reset_never_save(login, game_master, url, cast, hoard, club):
    client = login(game_master)
    resp = client.post(url, base(cast, split_do="add", split_add=str(hoard.pk)))
    assert resp.status_code == 200
    assert not SessionWrapup.objects.exists()
    assert [b.parcel for b in resp.context["form"].split_blocks] == [hoard]
    assert f'name="splits" value="{hoard.pk}"' in resp.content.decode()

    edited = base(cast, splits=str(hoard.pk), **shares(hoard, cast[0], coins=900))
    resp = client.post(url, {**edited, "split_reset": str(hoard.pk)})
    assert not SessionWrapup.objects.exists()
    row = resp.context["form"].rows[0]
    assert row.split_groups[0]["inputs"][-1]["bound"].value() == ["0", "2", "5", "0"]

    resp = client.post(url, {**edited, "split_remove": str(hoard.pk)})
    assert resp.context["form"].split_blocks == []
    assert not SessionWrapup.objects.exists()


def test_reset_uses_only_the_characters_still_ticked(login, game_master, url, cast, hoard):
    data = base(cast[:2], unticked=cast[2:], splits=str(hoard.pk), split_reset=str(hoard.pk))
    resp = login(game_master).post(url, data)
    row = next(r for r in resp.context["form"].rows if r.split_target)
    assert row.split_groups[0]["inputs"][-1]["bound"].value() == ["0", "5", "0", "1"]


def test_save_gives_each_share_and_leftovers_ask_once(login, game_master, url, cast, hoard):
    client = login(game_master)
    ids = line_ids(hoard)
    a, b, c, d = cast
    data = base(cast, splits=str(hoard.pk))
    for ch in cast:
        data.update(shares(hoard, ch, coins=250, **{ids["Torch"]: 2}))
    data.update(shares(hoard, a, **{ids["Sword"]: 1}))
    data.update(shares(hoard, b, **{ids["Dagger"]: 1, ids["Torch"]: 3}))

    resp = client.post(url, data)
    assert resp.status_code == 200
    assert resp.context["leftover_ask"] == "1 Torch and 3 cp are not assigned. Save without them?"
    assert not SessionWrapup.objects.exists()

    resp = client.post(url, {**data, "once_token": "t2", "split_leftovers_ok": "1"})
    assert resp.status_code == 302
    assert given(a) == {"Sword": 1, "Torch": 2, "coins": 250}
    assert given(b) == {"Dagger": 1, "Torch": 3, "coins": 250}
    assert given(c) == {"Torch": 2, "coins": 250}
    assert sum(given(ch).get("coins", 0) for ch in cast) == 1000
    assert sum(given(ch).get("Torch", 0) for ch in cast) == 9
    hoard.refresh_from_db()
    assert hoard.given_out_wrapup is None


def test_nothing_left_saves_without_asking(login, game_master, url, cast, club, torch):
    parcel = make_parcel(club, coins=0, lines=[(torch, 4)])
    data = base(cast, splits=str(parcel.pk))
    ids = line_ids(parcel)
    for ch in cast:
        data.update(shares(parcel, ch, **{ids["Torch"]: 1}))
    assert login(game_master).post(url, data).status_code == 302
    assert given(cast[0]) == {"Torch": 1}


def test_giving_more_than_the_parcel_holds_is_refused(login, game_master, url, cast, hoard):
    ids = line_ids(hoard)
    data = base(cast, splits=str(hoard.pk), split_leftovers_ok="1")
    data.update(shares(hoard, cast[0], **{ids["Sword"]: 1}))
    data.update(shares(hoard, cast[1], **{ids["Sword"]: 1}))
    resp = login(game_master).post(url, data)
    assert resp.status_code == 200
    assert "Hoard: you gave out more Sword than the parcel holds." in resp.content.decode()
    assert not SessionWrapup.objects.exists()
    assert not LedgerLine.objects.exists()


def test_unticked_character_share_is_not_given(login, game_master, url, cast, hoard):
    ids = line_ids(hoard)
    a, b, c, d = cast
    data = base([a, b, c], unticked=[d], splits=str(hoard.pk), split_leftovers_ok="1")
    for ch in cast:
        data.update(shares(hoard, ch, coins=250, **{ids["Torch"]: 2}))
    resp = login(game_master).post(url, data)
    assert resp.status_code == 302
    assert given(d) == {}
    assert sum(given(ch).get("coins", 0) for ch in cast) == 750


def test_unticked_character_share_counts_as_unassigned(login, game_master, url, cast, hoard):
    ids = line_ids(hoard)
    data = base(cast[:3], unticked=cast[3:], splits=str(hoard.pk))
    for ch in cast:
        data.update(shares(hoard, ch, coins=250, **{ids["Torch"]: 2}))
    resp = login(game_master).post(url, data)
    form = resp.context["form"]
    assert form.split_blocks[0].unassigned_text == "1 Sword, 1 Dagger, 4 Torch, 2 gp 5 sp 3 cp"


def test_two_parcels_merge_with_typed_loot(login, game_master, url, cast, club, torch, hoard):
    other = make_parcel(club, name="Cache", coins=100, lines=[(torch, 2)])
    ids, ids2 = line_ids(hoard), line_ids(other)
    a = cast[0]
    data = base(cast, splits=[str(hoard.pk), str(other.pk)], split_leftovers_ok="1")
    data.update(shares(hoard, a, coins=250, **{ids["Torch"]: 4}))
    data.update(shares(other, a, coins=100, **{ids2["Torch"]: 2}))
    data[f"c{a.pk}-coins_cp"] = "5"
    resp = login(game_master).post(url, data)
    assert resp.status_code == 302
    assert given(a) == {"coins": 355, "Torch": 6}
    assert LedgerLine.objects.filter(entry__character=a, item=torch).count() == 1


def test_one_time_shared_parcel_is_given_out_once(login, game_master, url, cast, club, torch):
    parcel = make_parcel(club, name="Once", coins=40, lines=[(torch, 4)], one_time=True)
    ids = line_ids(parcel)
    data = base(cast, splits=str(parcel.pk))
    for ch in cast:
        data.update(shares(parcel, ch, coins=10, **{ids["Torch"]: 1}))
    client = login(game_master)
    assert client.post(url, data).status_code == 302
    parcel.refresh_from_db()
    assert parcel.given_out_wrapup == SessionWrapup.objects.get()
    assert client.get(url).context["summary"]
    other = PlaySession.objects.create(
        club=club, title="Two", starts_at=datetime(2024, 6, 8, 18, 0, tzinfo=UTC)
    )
    again = client.post(
        reverse("play_sessions:wrapup", args=[club.slug, other.pk]),
        {**data, "once_token": "t9"},
    )
    assert again.status_code in (200, 302)
    assert SessionWrapup.objects.count() == 1
    assert sum(given(ch).get("coins", 0) for ch in cast) == 40


def test_guest_gm_own_character_is_not_a_target(login, club, session, club_admin, cast, hoard):
    guest = User.objects.create_user("guest@example.com", password="pw", display_name="Guest")
    m = Membership.objects.create(user=guest, club=club)
    table = SessionTable.objects.create(session=session, name="Guest", gm=guest, gm_is_guest=True)
    SessionAttendance.objects.filter(session=session).update(table=table)
    own = Character.objects.create(club=club, owner=m, name="Gwen")
    SessionAttendance.objects.create(session=session, character=own, played=True, table=table)
    base_url = reverse("play_sessions:wrapup", args=[club.slug, session.pk])
    resp = login(club_admin).get(base_url, {"table": table.pk, "split": hoard.pk})
    form = resp.context["form"]
    targets = {r.character.name for r in form.rows if r.split_target}
    assert targets == {"Aria", "Bo", "Cy", "Di"}
    assert own.pk in form.characters
    assert all(own.pk not in (t.character.pk for t in b.targets()) for b in form.split_blocks)
    assert form.split_blocks[0].unassigned_text == "1 Sword, 1 Dagger, 2 Torch, 3 cp"


def test_summary_line_counts_the_split(login, game_master, url, cast, hoard):
    plain = login(game_master).get(url)
    assert plain.context["give_text"] == "This will give no XP, points, loot or map credit."
    resp = login(game_master).get(url, {"split": hoard.pk})
    assert resp.context["give_text"] == "This will give coins or items to 4 characters."
    assert "+2 gp 5 sp, 1 item" in resp.content.decode()


def test_stale_or_unknown_parcel_is_refused_on_save(login, game_master, url, cast, hoard):
    data = base(cast, splits=["999999"])
    resp = login(game_master).post(url, data)
    assert resp.status_code == 200
    assert "no longer available" in resp.content.decode()
    assert not SessionWrapup.objects.exists()


def test_each_kind_parcel_is_not_a_split_parcel(login, game_master, url, cast, club):
    plain = LootParcel.objects.create(club=club, name="Plain", coins=50)
    resp = login(game_master).get(url, {"split": plain.pk})
    assert resp.context["form"].split_blocks == []


@pytest.mark.story("U2383")
@pytest.mark.parametrize(
    ("count", "share", "shown", "left"),
    [
        (2, 1550, "15 gp 5 sp", "nothing"),
        (3, 1033, "10 gp 3 sp 3 cp", "1 cp"),
    ],
)
@pytest.mark.story("U239504")
def test_split_gold_and_save_copper(
    login, game_master, club, session, url, cast, count, share, shown, left
):
    client = login(game_master)
    parcel = make_parcel(club, coins=3100)
    data = base(cast[:count], unticked=cast[count:], splits=str(parcel.pk))
    resp = client.post(url, {**data, "split_reset": str(parcel.pk)})
    form = resp.context["form"]
    assert form.split_blocks[0].unassigned_text == left
    html = resp.content.decode()
    tail = "nothing left" if left == "nothing" else f"{left} not assigned"
    assert f"31 gp: <span data-split-left>{tail}</span>" in html
    assert html.count(f"+{shown}") == count
    assert "3100 cp" not in html
    for row in form.split_blocks[0].targets():
        assert row.split_cp == share
        data.update(shares(parcel, row.character, coins=share))
    if count == 3:
        resp = client.post(url, data)
        assert resp.context["leftover_ask"] == "1 cp is not assigned. Save without it?"
        data.update(once_token="t2", split_leftovers_ok="1")
    assert client.post(url, data).status_code == 302
    assert [given(ch) for ch in cast[:count]] == [{"coins": share}] * count
    overview = reverse("play_sessions:wrapup_tables", args=[club.slug, session.pk])
    html = client.get(overview).content.decode()
    assert html.count(str(coins(share))) == count
    assert f"{share} cp" not in html


@pytest.mark.story("U247503")
def test_split_area_says_when_every_shared_parcel_is_added(login, game_master, url, cast, hoard):
    client = login(game_master)
    added = client.get(url, {"split": hoard.pk}).content.decode()
    assert "All shared parcels are added." in added
    assert "No shared parcels are available." not in added
    free = client.get(url).content.decode()
    assert "All shared parcels are added." not in free
    assert "No shared parcels are available." not in free


@pytest.mark.story("U247503")
def test_split_area_keeps_the_none_line_when_no_parcel_exists(login, game_master, url, cast):
    html = login(game_master).get(url).content.decode()
    assert "No shared parcels are available." in html
    assert "All shared parcels are added." not in html
