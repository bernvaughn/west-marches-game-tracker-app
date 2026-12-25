"""A magic item request keeps its type; the approver says who gets the item (U1514)."""

import pytest
from django.urls import reverse

from accounts.models import Membership, Message, User
from items.models import Item
from player_characters.models import Character
from starting_equipment.magic import ItemNotPickable, decide_request, pickable_items
from starting_equipment.models import MagicItemRequest, MagicStartingSlot

pytestmark = [pytest.mark.story("U1514"), pytest.mark.django_db]


@pytest.fixture
def admin(club):
    user = User.objects.create_user("type_admin@example.com", password="pw", display_name="Adm")
    Membership.objects.create(user=user, club=club, is_club_admin=True)
    return user


@pytest.fixture
def character(club, player):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(
        club=club, owner=owner, name="Mira", char_class="Fighter", level=5
    )


@pytest.fixture
def slot(character):
    return MagicStartingSlot.objects.create(
        character=character,
        rarity="uncommon",
        position=1,
        state=MagicStartingSlot.State.REQUESTED,
    )


@pytest.fixture
def req(club, character, slot):
    obj = MagicItemRequest.objects.create(
        club=club,
        character=character,
        slot=slot,
        name="Candle of the Deep",
        description="Burns underwater.",
        magic_type="wondrous",
    )
    obj.message = Message.objects.create(
        club=club,
        sender=character.owner,
        character=character,
        body="requests",
        kind=Message.Kind.MAGIC_ITEM_REQUEST,
    )
    obj.save(update_fields=["message"])
    slot.request = obj
    slot.save(update_fields=["request"])
    return obj


def _create_url(club, req):
    return reverse("items:create", args=[club.slug]) + f"?magic_request={req.pk}"


def _post_data(req, **extra):
    data = {
        "name": "Candle of the Deep",
        "description": "Burns underwater.",
        "rarity": "uncommon",
        "symbol": "!",
        "value": "50 gp",
        "magic_type": "wondrous",
        "magic_request": str(req.pk),
    }
    data.update(extra)
    return data


def _request_url(club, character, slot):
    return reverse(
        "starting_equipment:magic_request",
        kwargs={"club_slug": club.slug, "character_pk": character.pk, "slot_pk": slot.pk},
    )


@pytest.fixture
def open_slot(character):
    return MagicStartingSlot.objects.create(
        character=character, rarity="common", position=1, state="open"
    )


def test_request_page_and_modal_show_type_select(client, club, player, character, open_slot):
    client.force_login(player)
    url = _request_url(club, character, open_slot)
    assert 'id="id_magic_type"' in client.get(url).content.decode()
    modal = client.get(url, HTTP_HX_REQUEST="true").content.decode()
    assert 'id="id_magic_type"' in modal


def test_request_post_stores_type(client, club, player, character, open_slot):
    client.force_login(player)
    r = client.post(
        _request_url(club, character, open_slot),
        {"name": "Candle", "description": "Glows.", "magic_type": "wondrous"},
    )
    assert r.status_code == 302
    assert MagicItemRequest.objects.get(slot=open_slot).magic_type == "wondrous"


def test_request_post_without_type_stores_empty(client, club, player, character, open_slot):
    client.force_login(player)
    client.post(_request_url(club, character, open_slot), {"name": "Candle", "description": "x"})
    assert MagicItemRequest.objects.get(slot=open_slot).magic_type == ""


def test_request_post_unknown_type_is_an_error(client, club, player, character, open_slot):
    client.force_login(player)
    r = client.post(
        _request_url(club, character, open_slot),
        {"name": "Candle", "description": "x", "magic_type": "nonsense"},
    )
    assert r.status_code == 200
    assert not MagicItemRequest.objects.filter(slot=open_slot).exists()


def test_approval_form_prefills_type_and_asks_who_gets_it(client, club, admin, req):
    client.force_login(admin)
    html = client.get(_create_url(club, req)).content.decode()
    assert '<option value="wondrous" selected>' in html
    assert "Only for Mira" in html
    assert "Offer to every new character" in html
    assert 'id="id_magic_offer_one" value="one" checked' in html
    assert "Not allowed as starting equipment" not in html


def test_default_approval_is_personal(client, club, admin, req, slot, player):
    client.force_login(admin)
    r = client.post(_create_url(club, req), _post_data(req))
    assert r.status_code == 302
    item = Item.objects.get(club=club, name="Candle of the Deep")
    assert item.no_starting_equipment is True
    slot.refresh_from_db()
    assert slot.item == item
    membership = Membership.objects.get(user=player, club=club)
    assert item not in pickable_items(club, membership, "uncommon")


def test_offer_all_keeps_item_pickable(client, club, admin, req, player):
    client.force_login(admin)
    r = client.post(_create_url(club, req), _post_data(req, magic_offer="all"))
    assert r.status_code == 302
    item = Item.objects.get(club=club, name="Candle of the Deep")
    assert item.no_starting_equipment is False
    membership = Membership.objects.get(user=player, club=club)
    assert item in pickable_items(club, membership, "uncommon")


def test_decide_request_personal_item_flag(club, admin, req, make_magic_item):
    item = make_magic_item(club=club, name="Flagged", rarity="uncommon")
    item.no_starting_equipment = True
    item.save()
    with pytest.raises(ItemNotPickable):
        decide_request(req, admin, approve=True, item=item)
    decide_request(req, admin, approve=True, item=item, personal_item=True)
    req.refresh_from_db()
    assert req.status == MagicItemRequest.Status.APPROVED


def test_personal_item_still_checks_rarity(club, admin, req, make_magic_item):
    item = make_magic_item(club=club, name="Wrong", rarity="rare")
    item.no_starting_equipment = True
    item.save()
    with pytest.raises(ItemNotPickable):
        decide_request(req, admin, approve=True, item=item, personal_item=True)


def test_invalid_form_keeps_offer_choice(client, club, admin, req):
    client.force_login(admin)
    r = client.post(_create_url(club, req), _post_data(req, name="", magic_offer="all"))
    assert r.status_code == 200
    assert 'id="id_magic_offer_all" value="all" checked' in r.content.decode()


def test_confirm_modal_shows_type_label(client, club, admin, req):
    client.force_login(admin)
    url = reverse(
        "starting_equipment:magic_request_decide_confirm",
        args=[club.slug, req.pk, "approve"],
    )
    html = client.get(url, HTTP_HX_REQUEST="true").content.decode()
    assert req.get_magic_type_display() in html
