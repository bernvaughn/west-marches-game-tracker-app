import pytest
from django.urls import reverse

from accounts.models import Membership
from player_characters.models import Character
from player_items.models import PlayerItem

pytestmark = [pytest.mark.story("U574"), pytest.mark.django_db]


def test_inbox_total_equals_approvals_badge(club, club_admin, player, club_admin_client):
    owner = Membership.objects.get(user=player, club=club)
    aria = Character.objects.create(club=club, owner=owner, name="Aria", species="Elfish")
    PlayerItem.objects.create(club=club, character=aria, name="Sword", quantity=1, review="open")
    resp = club_admin_client.get(reverse("accounts:review_inbox", args=[club.slug]))
    assert resp.context["approvals_total"] == 2
    assert resp.context["total"] == resp.context["approvals_total"]
