"""Plain GET (no HX-Request) of the starting equipment full pages."""

import pytest
from django.urls import reverse

from starting_equipment.magic import ensure_slots
from starting_equipment.tests.test_approvals_archived import _create_pending_request

pytestmark = pytest.mark.django_db


@pytest.mark.story("U772")
@pytest.mark.parametrize("decision,title", [("approve", "Approve"), ("decline", "Decline")])
def test_decide_confirm_full_page(
    login, club, game_master, character_with_class_bg, magic_item, decision, title
):
    """A plain GET of the confirm page returns 200 with title, name and inbox link."""
    req = _create_pending_request(club, character_with_class_bg, magic_item)
    url = reverse(
        "starting_equipment:request_decide_confirm",
        kwargs={"club_slug": club.slug, "pk": req.pk, "decision": decision},
    )
    r = login(game_master).get(url)
    assert r.status_code == 200
    page = r.content.decode()
    assert title in page
    assert character_with_class_bg.name in page
    assert "Back to inbox" in page
    assert reverse("accounts:message_inbox", args=[club.slug]) in page


@pytest.mark.story("U772")
def test_magic_pick_full_page(login, club, player, character_with_class_bg, magic_template):
    """A plain GET of the pick page returns 200 with the rarity title."""
    character_with_class_bg.starting_equipment_claimed = True
    character_with_class_bg.level = 5
    character_with_class_bg.save()
    slot = ensure_slots(character_with_class_bg, magic_template)[0]
    url = reverse(
        "starting_equipment:magic_pick",
        args=[club.slug, character_with_class_bg.pk, slot.pk],
    )
    r = login(player).get(url)
    assert r.status_code == 200
    assert f"Pick a {slot.get_rarity_display()} magic item" in r.content.decode()
