import pytest
from django.urls import reverse

from accounts import review_inbox
from accounts.models import Membership
from character_options import custom_values as cv
from character_options.hooks_inbox import SOURCE
from character_options.models import CustomValueReview, Species
from player_characters.models import Character

pytestmark = [pytest.mark.story("U574"), pytest.mark.story("U517"), pytest.mark.django_db]


def _char(club, player, name, **kw):
    owner = Membership.objects.get(user=player, club=club)
    return Character.objects.create(club=club, owner=owner, name=name, **kw)


def _request(user, club):
    return type("R", (), {"user": user, "club": club})()


def _inbox(club):
    return reverse("accounts:review_inbox", args=[club.slug])


def test_items_match_pending_total(club, club_admin, player):
    _char(club, player, "Aria", species="Elfish")
    _char(club, player, "Bo", species=" elfish")
    kept = _char(club, player, "Cy", char_class="Bard")
    CustomValueReview.objects.create(
        club=club,
        character=kept,
        kind="classes",
        proposed="Bard",
        value_key="bard",
        outcome="kept",
    )
    option = Species.objects.create(club=club, name="Newt")
    added = _char(club, player, "Di", species="Newt", species_option=option)
    CustomValueReview.objects.create(
        club=club,
        character=added,
        kind="species",
        proposed="Newt",
        value_key="newt",
        outcome="added",
        species=option,
    )
    items = SOURCE.items(_request(club_admin, club))
    assert len(items) == cv.pending_total(club) == 2
    assert {i.title for i in items} == {"Species: Elfish", "Add features: Species Newt"}
    assert not any(i.quick_approve or i.quick_reject for i in items)


def test_visible_to_admin_only(club, club_admin, game_master, player):
    assert SOURCE.visible(_request(club_admin, club))
    assert not SOURCE.visible(_request(game_master, club))
    assert not SOURCE.visible(_request(player, club))


def test_preview_and_decide(club, club_admin, club_admin_client, player):
    _char(club, player, "Aria", species="Elfish")
    key = SOURCE.items(_request(club_admin, club))[0].item_key
    url = reverse("accounts:review_inbox_preview", args=[club.slug, SOURCE.key, key])
    body = club_admin_client.get(url)
    assert body.status_code == 200 and "Aria" in body.content.decode()
    bad = reverse("accounts:review_inbox_preview", args=[club.slug, SOURCE.key, "g-species-!!"])
    assert club_admin_client.get(bad).status_code == 404
    done = club_admin_client.post(
        reverse("accounts:review_inbox_decide", args=[club.slug]),
        {"source": SOURCE.key, "item_key": key, "action": "approve", "reason": ""},
        follow=True,
    )
    assert review_inbox.OPEN_PAGE in [str(m) for m in done.context["messages"]]
