"""A loot parcel can be found at a map location (U2369)."""

import os
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import pytest
from django.urls import reverse

from ledger.models import LootParcel
from ledger.parcels import ParcelForm, placed_parcels_for
from map.models import HexMap, Location, Tile

pytestmark = pytest.mark.story("U2369")


def _location(club, name="Ruin", map_name="Map A"):
    hex_map = HexMap.objects.create(club=club, name=map_name)
    tile = Tile.objects.create(map=hex_map, q=1, r=2)
    return Location.objects.create(tile=tile, name=name)


def _post(club, **extra):
    return {"kind": "each", "name": "Loot", "coins_gp": 5, "one_time": "", **extra}


def _formset():
    return {
        "line-TOTAL_FORMS": 20,
        "line-INITIAL_FORMS": 0,
        "line-MIN_NUM_FORMS": 0,
        "line-MAX_NUM_FORMS": 20,
    }


def test_admin_sets_place_and_list_shows_and_filters(club, club_admin, login):
    place = _location(club)
    client = login(club_admin)
    data = {**_post(club, location=place.pk), **_formset()}
    response = client.post(reverse("ledger:parcel_create", args=[club.slug]), data)
    assert response.status_code == 302
    LootParcel.objects.create(club=club, name="Loose", coins=3)
    parcel = LootParcel.objects.get(name="Loot")
    assert parcel.location == place

    url = reverse("ledger:parcels", args=[club.slug])
    body = client.get(url).content.decode()
    assert "Loot" in body and "Loose" in body and "Not placed" in body
    body = client.get(url, {"location": place.pk}).content.decode()
    assert "Loot" in body and "Loose" not in body
    body = client.get(url, {"location": "none"}).content.decode()
    assert "Loose" in body and ">Loot<" not in body


@pytest.mark.parametrize("value", ["abc", "999999", "other"])
def test_bad_or_foreign_filter_shows_all(club, other_club, club_admin, login, value):
    foreign = _location(other_club, "Foreign")
    LootParcel.objects.create(club=other_club, name="Theirs", coins=1, location=foreign)
    LootParcel.objects.create(club=club, name="Mine", coins=1, location=_location(club))
    LootParcel.objects.create(club=club, name="Loose", coins=1)
    value = foreign.pk if value == "other" else value
    response = login(club_admin).get(
        reverse("ledger:parcels", args=[club.slug]), {"location": value}
    )
    body = response.content.decode()
    assert "Mine" in body and "Loose" in body


def test_form_refuses_other_club_location(club, other_club):
    foreign = _location(other_club)
    form = ParcelForm({"kind": "each", "name": "X", "coins": 1, "location": foreign.pk}, club=club)
    assert not form.is_valid()
    assert "location" in form.errors


def test_form_without_club_does_not_crash():
    assert "location" in ParcelForm().fields


def test_option_text_and_empty_choice(club):
    place = _location(club, "Ruin", "Map A")
    field = ParcelForm(club=club).fields["location"]
    assert field.empty_label == "Not placed"
    assert [label for _, label in field.choices][1:] == ["Map A: Ruin"]
    assert place.pk


def test_old_client_keeps_place(club, club_admin, login):
    place = _location(club)
    parcel = LootParcel.objects.create(club=club, name="Loot", coins=1, location=place)
    data = {"name": "Loot", "coins_gp": 1, **_formset(), "line-INITIAL_FORMS": 0}
    login(club_admin).post(reverse("ledger:parcel_edit", args=[club.slug, parcel.pk]), data)
    parcel.refresh_from_db()
    assert parcel.location == place


def test_deleting_location_keeps_parcel(club):
    place = _location(club)
    parcel = LootParcel.objects.create(club=club, name="Loot", coins=1, location=place)
    place.delete()
    parcel.refresh_from_db()
    assert parcel.location is None


def test_placed_parcels_for(club, other_club):
    place = _location(club)
    placed = LootParcel.objects.create(club=club, name="A", coins=1, location=place)
    LootParcel.objects.create(club=club, name="B", coins=1)
    LootParcel.objects.create(club=club, name="C", coins=1, location=place).delete()
    assert list(placed_parcels_for(club)) == [placed]
    assert not placed_parcels_for(other_club).exists()


def test_form_page_shows_found_at(club, club_admin, login):
    response = login(club_admin).get(reverse("ledger:parcel_create", args=[club.slug]))
    assert "Found at" in response.content.decode()


SCRIPT = dedent(
    """
    import django

    django.setup()

    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    before = [("ledger", "0011_lootparcel_kind_one_time")]
    after = [("ledger", "0012_lootparcel_location")]

    def migrate(target):
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        return executor.loader.project_state(target).apps

    apps = migrate(before)
    club = apps.get_model("accounts", "Club").objects.create(name="Old Club", slug="old")
    parcel = apps.get_model("ledger", "LootParcel").objects.create(club=club, name="Old", coins=4)

    apps = migrate(after)
    assert apps.get_model("ledger", "LootParcel").objects.get(pk=parcel.pk).location_id is None
    """
)


def test_old_parcels_survive_migration(tmp_path):
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": "1",
        "DATABASE_PATH": str(tmp_path / "db.sqlite3"),
    }
    result = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=Path(__file__).resolve().parents[2],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
