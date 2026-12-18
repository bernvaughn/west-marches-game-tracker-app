"""Tests that the hit point contract keeps today's numbers."""

import pytest

from accounts.models import Membership
from character_build import numbers
from character_build.tests import hp_factories as factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U742")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def test_max_hp_stays_the_stored_number(club, owner):
    fighter = factories.hand_fighter(club, owner, level=3, max_hp=28)
    number = numbers.sheet_number(fighter, "max_hp")
    assert number.total == 28
    assert number.base.label == numbers.BY_HAND
    assert number.base_kind == numbers.HAND
