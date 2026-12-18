"""Retire with a replacement on the item page (U711)."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from items.models import Item
from ledger.services import Line, item_quantities, record
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("U711")]

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def new(club):
    return Item.objects.create(club=club, name="New Rope", value_cp=250)


@pytest.fixture
def url(club, item):
    return reverse("items:retire", args=[club.slug, item.pk])


@pytest.fixture
def detail_url(club, item):
    return reverse("items:detail", args=[club.slug, item.pk])


@pytest.fixture
def holder(club, player, item):
    owner = Membership.objects.get(user=player, club=club)
    character = Character.objects.create(club=club, owner=owner, name="Holder")
    record(character, "award", [Line(item=item, quantity=3)])
    return character


def reload(obj):
    return type(obj).objects.get(pk=obj.pk)


def test_get_shows_the_picker_as_modal_and_as_page(club_admin_client, url):
    modal = club_admin_client.get(url, **HX)
    assert modal.status_code == 200
    assert "Replace with" in modal.content.decode()
    assert "modal-header" in modal.content.decode()
    page = club_admin_client.get(url)
    assert page.status_code == 200
    assert "Replace with" in page.content.decode()
    assert "<html" in page.content.decode()


def test_detail_page_links_to_the_retire_form(club_admin_client, detail_url, url):
    html = club_admin_client.get(detail_url).content.decode()
    assert f'href="{url}"' in html
    assert f'hx-get="{url}"' in html


def test_blank_replacement_retires_as_before(club_admin_client, url, item, detail_url):
    response = club_admin_client.post(url, {"replace_with": ""})
    assert response.status_code == 302
    assert response.url == detail_url
    assert reload(item).retired


def test_confirm_step_shows_the_preview_and_changes_nothing(
    club_admin_client, url, item, new, holder
):
    response = club_admin_client.post(url, {"replace_with": new.pk}, **HX)
    assert response.status_code == 200
    html = response.content.decode()
    assert "replacement-preview" in html
    assert "Holders" in html and "Copies" in html
    assert "Old price" in html and "New price" in html
    assert "does not swap copies back" in html
    assert 'name="confirm" value="1"' in html
    assert not reload(item).retired
    assert item_quantities(holder) == {item.pk: 3}


def test_confirm_swaps_copies_and_retires(club_admin_client, url, item, new, holder, detail_url):
    response = club_admin_client.post(url, {"replace_with": new.pk, "confirm": "1"}, follow=True)
    assert reload(item).retired
    assert item_quantities(holder) == {new.pk: 3}
    text = " ".join(str(m) for m in response.context["messages"])
    assert "Rope retired. 3 copies for 1 character are now New Rope." in text


def test_confirm_with_htmx_redirects_to_the_item(club_admin_client, url, new, detail_url):
    response = club_admin_client.post(url, {"replace_with": new.pk, "confirm": "1"}, **HX)
    assert response["HX-Redirect"] == detail_url


def test_refusal_same_item(club_admin_client, url, item):
    response = club_admin_client.post(url, {"replace_with": item.pk, "confirm": "1"}, **HX)
    assert response.status_code == 200
    assert "alert-danger" in response.content.decode()
    assert not reload(item).retired


def test_refusal_retired_replacement(club_admin_client, url, item, new):
    new.retired = True
    new.save()
    response = club_admin_client.post(url, {"replace_with": new.pk}, **HX)
    assert response.status_code == 200
    assert "alert-danger" in response.content.decode()
    assert "replacement-preview" not in response.content.decode()
    assert not reload(item).retired


def test_refusal_other_club(club_admin_client, url, item, other_club):
    foreign = Item.objects.create(club=other_club, name="Foreign", value_cp=1)
    response = club_admin_client.post(url, {"replace_with": foreign.pk, "confirm": "1"}, **HX)
    assert response.status_code == 200
    assert "valid choice" in response.content.decode()
    assert not reload(item).retired


def test_refusal_stacked_mismatch(club_admin_client, url, item, club, holder):
    stacked = Item.objects.create(
        club=club, name="Arrows", value_cp=100, is_stacked=True, unit_name="arrow", value_units=20
    )
    response = club_admin_client.post(url, {"replace_with": stacked.pk, "confirm": "1"}, **HX)
    assert response.status_code == 200
    assert "alert-danger" in response.content.decode()
    assert not reload(item).retired
    assert item_quantities(holder) == {item.pk: 3}


def test_already_retired_item_redirects_with_the_error(
    club_admin_client, url, item, new, detail_url
):
    item.retired = True
    item.save()
    for response in (
        club_admin_client.get(url),
        club_admin_client.post(url, {"replace_with": new.pk}),
    ):
        assert response.status_code == 302
        assert response.url == detail_url
    page = club_admin_client.get(detail_url)
    assert "Rope is already retired." in page.content.decode()


def test_non_admin_gets_403(login, player, url, new):
    client = login(player)
    assert client.get(url).status_code == 403
    assert client.post(url, {"replace_with": new.pk, "confirm": "1"}).status_code == 403


def test_bulk_retire_has_no_picker(club_admin_client, club, item):
    response = club_admin_client.post(
        reverse("items:bulk_retire", args=[club.slug]), {"ids": str(item.pk)}, **HX
    )
    assert "Replace with" not in response.content.decode()
