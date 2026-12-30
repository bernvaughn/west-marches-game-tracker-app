"""The player stall page shows plural unit names (U127)."""

import pytest
from django.urls import reverse

from items.tests.factories import make_parchment
from ledger.services import Line, record
from player_characters.models import JunkMark

pytestmark = [pytest.mark.django_db, pytest.mark.story("U127")]


def test_stall_page_uses_plural_units(login, club, character, other_character):
    item = make_parchment(club)
    record(character, "award", [Line(item=item, quantity=5)])
    JunkMark.objects.create(character=character, item=item, quantity=5)
    character.shop_open = True
    character.save()
    url = reverse("shops:player_shop", args=[club.slug, character.pk])
    html = login(other_character.owner.user).get(url).content.decode()
    assert "1 gp per 10 sheets" in html
    assert "5 sheets of Parchment for sale" in html
