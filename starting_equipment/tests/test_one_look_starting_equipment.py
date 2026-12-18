import pytest
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from accounts.models import Message
from player_characters.models import Character
from starting_equipment.models import (
    MagicItemRequest,
    MagicStartingSlot,
    StartingEquipmentRequest,
    StartingEquipmentTemplate,
)

pytestmark = pytest.mark.django_db


def _get(login, user, name, club, *args):
    url = reverse(f"starting_equipment:{name}", args=[club.slug, *args])
    return login(user).get(url).content.decode()


@pytest.mark.story("U641")
def test_template_list_active_uses_badge(club, club_admin, template, login):
    page = _get(login, club_admin, "templates", club)
    assert "wm-badge--success" in page
    assert 'class="badge' not in page


@pytest.mark.story("U640")
@pytest.mark.story("U660")
def test_template_detail_date_and_empty_state(club, club_admin, login):
    empty = StartingEquipmentTemplate.objects.create(club=club, name="Empty", is_active=True)
    page = _get(login, club_admin, "template_detail", club, empty.pk)
    assert date_format(empty.created, "DATETIME_FORMAT") in page
    assert "wm-empty" in page
    assert "alert-info" not in page


@pytest.mark.story("U639")
def test_entry_pages_back_labels(club, club_admin, template, login):
    listing = _get(login, club_admin, "class_entry_list", club, template.pk)
    form = _get(login, club_admin, "class_entry_create", club, template.pk)
    assert "Back to template" in listing
    assert "Back to entries" in form


@pytest.mark.story("U639")
def test_magic_decide_confirm_page_has_back_link(club, club_admin, player, login):
    owner = club.memberships.get(user=player)
    character = Character.objects.create(club=club, owner=owner, name="Mira")
    slot = MagicStartingSlot.objects.create(
        character=character,
        rarity="uncommon",
        position=1,
        state=MagicStartingSlot.State.REQUESTED,
    )
    req = MagicItemRequest.objects.create(
        club=club, character=character, slot=slot, name="Ring", description="d"
    )
    Message.objects.create(club=club, sender=owner, character=character, body="x")
    page = _get(login, club_admin, "magic_request_decide_confirm", club, req.pk, "decline")
    assert "Back to inbox" in page
    assert "breadcrumb" not in page


@pytest.mark.story("U640")
def test_status_row_decided_date_house_format(
    club, player, login, game_master, character_with_class_bg, magic_option
):
    decided = timezone.now()
    req = StartingEquipmentRequest.objects.create(
        club=club,
        character=character_with_class_bg,
        item=magic_option.item,
        quantity=1,
        status=StartingEquipmentRequest.Status.APPROVED,
        decided_by=game_master,
        decided_at=decided,
    )
    url = reverse(
        "starting_equipment:request_status", kwargs={"club_slug": club.slug, "pk": req.pk}
    )
    page = login(player).get(url, HTTP_HX_REQUEST="true").content.decode()
    assert date_format(decided, "DATETIME_FORMAT") in page
