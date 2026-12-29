import pytest
from django.http import Http404
from django.test import Client
from django.urls import reverse

from items.models import Item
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
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 100,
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
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 75,
        "line-TOTAL_FORMS": 2,
        "line-INITIAL_FORMS": 2,
        "line-0-id": parcel.lines.first().pk,
        "line-0-item": parcel.lines.first().item.pk,
        "line-0-quantity": 3,
        "line-1-id": parcel.lines.last().pk,
        "line-1-item": parcel.lines.last().item.pk,
        "line-1-quantity": 1,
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
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 0,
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
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 5,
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
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 0,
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
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 0,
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
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 0,
        "line-TOTAL_FORMS": 1,
        "line-INITIAL_FORMS": 0,
        "line-0-item": item.pk,
        "line-0-quantity": 1,
    }
    response = client.post(url, data)
    assert response.status_code == 200
    assert "Select a valid choice" in response.content.decode()
    assert not LootParcel.objects.filter(name="Retired Item Parcel").exists()
    assert not LootParcelLine.objects.exists()


def test_other_club_item_refused(club, other_club, game_master, login, item):
    other_club_item = type(item)(club=other_club, name="Other Club Item", value_cp=50)
    other_club_item.save()
    client = login(game_master)
    url = reverse("ledger:parcel_create", args=[club.slug])
    data = {
        "name": "Other Club Item Parcel",
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 0,
        "line-TOTAL_FORMS": 1,
        "line-INITIAL_FORMS": 0,
        "line-0-item": other_club_item.pk,
        "line-0-quantity": 1,
    }
    response = client.post(url, data)
    assert response.status_code == 200
    assert "Select a valid choice" in response.content.decode()
    assert not LootParcel.objects.filter(name="Other Club Item Parcel").exists()
    assert not LootParcelLine.objects.exists()


def test_other_club_item_absent_from_create_page(club, other_club, game_master, login):
    Item.objects.create(club=other_club, name="SecretOtherClubThing", value_cp=5)
    client = login(game_master)
    response = client.get(reverse("ledger:parcel_create", args=[club.slug]))
    assert response.status_code == 200
    assert "SecretOtherClubThing" not in response.content.decode()


def test_edit_keeps_since_retired_line(club, game_master, login, parcel, item):
    item.retired = True
    item.save()
    client = login(game_master)
    url = reverse("ledger:parcel_edit", args=[club.slug, parcel.pk])
    lines = list(parcel.lines.all())
    data = {
        "name": "Renamed",
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 50,
        "line-TOTAL_FORMS": 2,
        "line-INITIAL_FORMS": 2,
        "line-0-id": lines[0].pk,
        "line-0-item": lines[0].item_id,
        "line-0-quantity": 4,
        "line-1-id": lines[1].pk,
        "line-1-item": lines[1].item_id,
        "line-1-quantity": 1,
    }
    assert client.post(url, data).status_code == 302
    assert parcel.lines.get(pk=lines[0].pk).quantity == 4
    assert "(retired)" in client.get(reverse("ledger:parcels", args=[club.slug])).content.decode()


def test_picker_renders_label_select_button_and_session(club, game_master, parcel, rf):
    from django.template.loader import render_to_string

    request = rf.get("/x/?session=7&parcel=1")
    html = render_to_string(
        "ledger/_parcel_picker.html",
        {"parcels": [parcel], "selected_parcel": parcel},
        request=request,
    )
    assert 'for="parcel-picker"' in html
    assert 'id="parcel-picker" name="parcel"' in html
    assert "Fill from parcel" in html
    assert 'name="session" value="7"' in html
    assert 'name="parcel" value' not in html
    assert "Choose a parcel" in html


def test_parcel_from_query_valid(club, game_master, parcel, rf):
    request = rf.get("/x/", {"parcel": parcel.pk})
    request.club = club
    request.user = game_master
    assert parcel_from_query(request) == parcel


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


# --- Parcel kinds and one-time parcels ---

kind_story = pytest.mark.story("U2367")


@pytest.fixture
def session_wrapup(club, game_master):
    from django.utils import timezone

    from play_sessions.models import PlaySession, SessionWrapup

    session = PlaySession.objects.create(club=club, title="Night", starts_at=timezone.now())
    return SessionWrapup.objects.create(session=session, created_by=game_master)


def _parcel_post(item, **extra):
    data = {
        "name": "Hoard",
        "kind": "shared",
        "coins_pp": 0,
        "coins_gp": 0,
        "coins_sp": 0,
        "coins_cp": 100,
        "line-TOTAL_FORMS": 1,
        "line-INITIAL_FORMS": 0,
        "line-0-item": item.pk,
        "line-0-quantity": 2,
    }
    data.update(extra)
    return data


@kind_story
@pytest.mark.parametrize("who", ["game_master", "club_admin"])
def test_gm_and_admin_make_both_kinds(request, club, login, item, who):
    client = login(request.getfixturevalue(who))
    url = reverse("ledger:parcel_create", args=[club.slug])
    assert client.post(url, _parcel_post(item, one_time="on")).status_code == 302
    assert client.post(url, _parcel_post(item, name="Each", kind="each")).status_code == 302
    shared = LootParcel.objects.get(name="Hoard")
    each = LootParcel.objects.get(name="Each")
    assert (shared.kind, shared.one_time) == ("shared", True)
    assert (each.kind, each.one_time) == ("each", False)


@kind_story
def test_non_gm_cannot_make_a_parcel(club, player, login, item):
    url = reverse("ledger:parcel_create", args=[club.slug])
    assert login(player).post(url, _parcel_post(item)).status_code == 403


@kind_story
def test_coins_label_follows_kind(club, game_master, parcel, login):
    from ledger.parcels import ParcelForm

    assert ParcelForm(club=club).fields["coins"].label == "Coins per character"
    shared = ParcelForm({"kind": "shared", "name": "x"}, club=club)
    assert shared.fields["coins"].label == "Coins for the table"
    parcel.kind = "shared"
    assert ParcelForm(instance=parcel, club=club).fields["coins"].label == "Coins for the table"


@kind_story
def test_old_row_is_each_and_not_one_time(parcel):
    parcel.refresh_from_db()
    assert parcel.kind == "each"
    assert parcel.one_time is False
    assert parcel.is_given_out is False


@kind_story
def test_list_shows_kind_total_and_given_out(club, game_master, login, parcel, session_wrapup):
    shared = LootParcel.objects.create(
        club=club,
        name="Dragon",
        coins=10,
        kind="shared",
        one_time=True,
        created_by=game_master,
    )
    client = login(game_master)
    url = reverse("ledger:parcels", args=[club.slug])
    html = client.get(url).content.decode()
    assert "Shared by the table" in html
    assert "Available" in html
    assert "Given out" not in html
    shared.given_out_wrapup = session_wrapup
    shared.save()
    html = client.get(url).content.decode()
    assert "Given out" in html


@kind_story
def test_unticking_one_time_clears_the_mark(club, game_master, login, item, session_wrapup):
    p = LootParcel.objects.create(
        club=club,
        name="Hoard",
        coins=5,
        one_time=True,
        given_out_wrapup=session_wrapup,
        created_by=game_master,
    )
    LootParcelLine.objects.create(parcel=p, item=item, quantity=1)
    url = reverse("ledger:parcel_edit", args=[club.slug, p.pk])
    data = _parcel_post(item, kind="each", line_INITIAL=0)
    data.update({"line-INITIAL_FORMS": 1, "line-0-id": p.lines.get().pk, "line-0-parcel": p.pk})
    assert login(game_master).post(url, data).status_code == 302
    p.refresh_from_db()
    assert p.one_time is False
    assert p.given_out_wrapup is None


@kind_story
def test_picker_excludes_shared_and_one_time(club, game_master, parcel):
    from ledger.parcels import parcels_for

    shared = LootParcel.objects.create(club=club, name="S", coins=1, kind="shared")
    once = LootParcel.objects.create(club=club, name="O", coins=1, one_time=True)
    assert list(parcels_for(club)) == [parcel]
    assert set(parcels_for(club, one_time=True)) == {parcel, once}
    assert shared not in parcels_for(club, one_time=True)


@kind_story
def test_club_export_has_the_new_fields(club, game_master, parcel):
    import io
    import zipfile

    from core.club_export import build_export

    with zipfile.ZipFile(io.BytesIO(build_export(club))) as z:
        text = " ".join(z.read(n).decode() for n in z.namelist() if "lootparcel" in n.lower())
    assert text
    assert '"kind"' in text and '"one_time"' in text and '"given_out_wrapup"' in text
