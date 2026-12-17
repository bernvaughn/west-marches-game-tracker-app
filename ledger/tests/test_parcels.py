import pytest
from django.http import Http404
from django.test import Client
from django.urls import reverse

from ledger.models import LootParcel, LootParcelLine
from ledger.parcels import parcel_from_query, parcel_prefill

pytestmark = pytest.mark.story("U578")


@pytest.fixture
def parcel(club, game_master, item, second_item):
    p = LootParcel.objects.create(club=club, name="Cave Loot", coins=50, created_by=game_master)
    LootParcelLine.objects.create(parcel=p, item=item, quantity=2)
    LootParcelLine.objects.create(parcel=p, item=second_item, quantity=1)
    return p


def test_gm_can_list_parcels(club, game_master, login, parcel):
    client = login(game_master)
    url = reverse("ledger:parcels", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200
    assert parcel.name in response.content.decode()


def test_club_admin_can_list_parcels(club, club_admin, login, parcel):
    client = login(club_admin)
    url = reverse("ledger:parcels", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 200


def test_player_cannot_list_parcels(club, player, login, parcel):
    client = login(player)
    url = reverse("ledger:parcels", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 403


def test_gm_can_create_parcel(club, game_master, login, item, second_item):
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": "New Parcel",
        "coins": 100,
        "line-TOTAL_FORMS": 2,
        "line-INITIAL_FORMS": 0,
        "line-0-item": item.pk,
        "line-0-quantity": 2,
        "line-1-item": second_item.pk,
        "line-1-quantity": 1,
    }
    response = client.post(url, data)
    assert response.status_code == 302
    assert LootParcel.objects.filter(club=club, name="New Parcel").exists()


def test_gm_can_edit_parcel(club, game_master, login, parcel):
    client = login(game_master)
    url = reverse("ledger:parcel_edit", args=[club.slug, parcel.pk])
    data = {
        "name": "Updated Name",
        "coins": 75,
        "line-TOTAL_FORMS": 1,
        "line-INITIAL_FORMS": 2,
        "line-0-id": parcel.lines.first().pk,
        "line-0-item": parcel.lines.first().item.pk,
        "line-0-quantity": 3,
        "line-1-id": parcel.lines.last().pk,
        "line-1-DELETE": "on",
    }
    response = client.post(url, data)
    assert response.status_code == 302
    parcel.refresh_from_db()
    assert parcel.name == "Updated Name"
    assert parcel.coins == 75
    assert parcel.lines.count() == 1


def test_gm_can_delete_parcel(club, game_master, login, parcel):
    client = login(game_master)
    url = reverse("ledger:parcel_delete", args=[club.slug, parcel.pk])
    response = client.post(url)
    assert response.status_code == 302
    assert not LootParcel.objects.filter(pk=parcel.pk).exists()


def test_player_cannot_create_parcel(club, player, login):
    client = login(player)
    url = reverse("ledger:parcel_create", args=[club.slug])
    response = client.get(url)
    assert response.status_code == 403


def test_player_cannot_edit_parcel(club, player, login, parcel):
    client = login(player)
    url = reverse("ledger:parcel_edit", args=[club.slug, parcel.pk])
    response = client.get(url)
    assert response.status_code == 403


def test_player_cannot_delete_parcel(club, player, login, parcel):
    client = login(player)
    url = reverse("ledger:parcel_delete", args=[club.slug, parcel.pk])
    response = client.post(url)
    assert response.status_code == 403


def test_other_club_parcel_404(club, other_club, game_master, login, item):
    other_parcel = LootParcel.objects.create(
        club=other_club, name="Other Club Parcel", coins=10, created_by=game_master
    )
    client = login(game_master)
    url = reverse("ledger:parcel_edit", args=[club.slug, other_parcel.pk])
    response = client.get(url)
    assert response.status_code == 404

    url = reverse("ledger:parcel_delete", args=[club.slug, other_parcel.pk])
    response = client.post(url)
    assert response.status_code == 404


def test_duplicate_name_refused(club, game_master, login, parcel):
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": parcel.name,
        "coins": 0,
        "line-TOTAL_FORMS": 0,
        "line-INITIAL_FORMS": 0,
    }
    response = client.post(url, data)
    assert response.status_code == 200  # Form re-rendered with error
    content = response.content.decode()
    assert "already exists" in content.lower()


def test_same_name_other_club_allowed(club, other_club, game_master, login, item):
    LootParcel.objects.create(club=other_club, name="Shared Name", coins=5, created_by=game_master)
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": "Shared Name",
        "coins": 5,
        "line-TOTAL_FORMS": 0,
        "line-INITIAL_FORMS": 0,
    }
    response = client.post(url, data)
    assert response.status_code == 302
    assert LootParcel.objects.filter(club=club, name="Shared Name").exists()


def test_duplicate_item_line_refused(club, game_master, login, item):
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": "Dup Item Parcel",
        "coins": 0,
        "line-TOTAL_FORMS": 2,
        "line-INITIAL_FORMS": 0,
        "line-0-item": item.pk,
        "line-0-quantity": 1,
        "line-1-item": item.pk,
        "line-1-quantity": 1,
    }
    response = client.post(url, data)
    assert response.status_code == 200  # Form re-rendered with error


def test_empty_parcel_refused(club, game_master, login):
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": "Empty Parcel",
        "coins": 0,
        "line-TOTAL_FORMS": 0,
        "line-INITIAL_FORMS": 0,
    }
    response = client.post(url, data)
    assert response.status_code == 200  # Form re-rendered with error


def test_retired_item_refused(club, game_master, login, item):
    item.retired = True
    item.save()
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": "Retired Item Parcel",
        "coins": 0,
        "line-TOTAL_FORMS": 1,
        "line-INITIAL_FORMS": 0,
        "line-0-item": item.pk,
        "line-0-quantity": 1,
    }
    response = client.post(url, data)
    assert response.status_code == 200  # Form re-rendered with error


def test_other_club_item_refused(club, other_club, game_master, login, item):
    other_item = LootParcelLine.__class__  # noqa: F841 - just checking import works
    other_club_item = type(item)(club=other_club, name="Other Club Item", value_cp=50)
    other_club_item.save()
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": "Other Club Item Parcel",
        "coins": 0,
        "line-TOTAL_FORMS": 1,
        "line-INITIAL_FORMS": 0,
        "line-0-item": other_club_item.pk,
        "line-0-quantity": 1,
    }
    response = client.post(url, data)
    assert response.status_code == 200  # Form re-rendered with error


def test_parcel_prefill(club, game_master, item, second_item):
    parcel = LootParcel.objects.create(
        club=club, name="Test Parcel", coins=100, created_by=game_master
    )
    LootParcelLine.objects.create(parcel=parcel, item=item, quantity=2)
    LootParcelLine.objects.create(parcel=parcel, item=second_item, quantity=1)
    data = parcel_prefill(parcel)
    assert data["coins"] == 100
    assert len(data["lines"]) == 2
    assert (item, 2) in data["lines"]
    assert (second_item, 1) in data["lines"]


def test_parcel_prefill_skips_retired_item(club, game_master, item):
    parcel = LootParcel.objects.create(
        club=club, name="Test Parcel", coins=100, created_by=game_master
    )
    LootParcelLine.objects.create(parcel=parcel, item=item, quantity=2)
    item.retired = True
    item.save()
    data = parcel_prefill(parcel)
    assert data["coins"] == 100
    assert len(data["lines"]) == 0


def test_parcel_from_query_none(club, game_master):
    client = Client()
    client.force_login(game_master)
    # Simulate a request with no parcel param
    request = client.get("/fake/").wsgi_request
    result = parcel_from_query(request)
    assert result is None


def test_parcel_from_query_other_club_404(club, other_club, game_master):
    other_parcel = LootParcel.objects.create(
        club=other_club, name="Other", coins=10, created_by=game_master
    )
    client = Client()
    client.force_login(game_master)
    request = client.get(f"/?parcel={other_parcel.pk}").wsgi_request
    with pytest.raises(Http404):
        parcel_from_query(request)


def test_nav_entry_shows_for_gm(club, game_master, login):
    client = login(game_master)
    url = reverse("ledger:index", args=[club.slug])
    response = client.get(url)
    content = response.content.decode()
    assert "Loot parcels" in content


def test_nav_entry_hidden_for_player(club, player, login):
    client = login(player)
    url = reverse("ledger:index", args=[club.slug])
    response = client.get(url)
    content = response.content.decode()
    assert "Loot parcels" not in content


def test_deleting_parcel_leaves_ledger_entries(club, game_master, login, parcel, character):
    from ledger.models import LedgerEntry

    client = login(game_master)
    LedgerEntry.objects.create(club=club, character=character, kind="award")
    entry_count = LedgerEntry.objects.filter(club=club).count()

    url = reverse("ledger:parcel_delete", args=[club.slug, parcel.pk])
    response = client.post(url)
    assert response.status_code == 302

    assert LedgerEntry.objects.filter(club=club).count() == entry_count
