"""Tests of the Choose spells row of the ready card."""

import pytest
from django.utils import timezone

from accounts.models import Membership
from accounts.tests.test_dashboard_ready import _ready_result
from character_build.tests.hp_factories import _fighter
from spells import pick_service
from spells.models import Spell
from spells.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U757")]


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _rows(club, player, character):
    return {r["key"]: r for r in _ready_result(club, player, character)["rows"]}


def test_row_shows_for_a_wizard_with_no_picks(club, player, owner):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    row = _rows(club, player, character)["spells"]
    assert row["label"] == "Choose spells"
    assert row["detail"] == "Wizard"
    assert row["url"].endswith(f"/characters/{character.pk}/choose/")


def test_row_goes_when_the_picks_match_the_counts(club, player, owner):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    key = f"class-{wizard.pk}"
    new = []
    for n in range(3):
        spell = Spell.objects.create(club=club, name=f"C{n}", level=0, edition="2024")
        new.append((key, "cantrip", spell.pk))
    for n in range(6):
        spell = Spell.objects.create(club=club, name=f"S{n}", level=1, edition="2024")
        new.append((key, "spell", spell.pk))
    pick_service.choose(character, new, by=owner)
    assert "spells" not in _rows(club, player, character)


def test_row_is_hidden_for_a_dead_character_and_a_fighter(club, player, owner):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    character.died_on = timezone.localdate()
    character.save()
    assert "spells" not in _rows(club, player, character)
    fighter = factories.caster(club, owner, [(_fighter(club), 3)])
    assert "spells" not in _rows(club, player, fighter)


def test_the_row_adds_two_queries_at_most(club, owner, django_assert_max_num_queries):
    from accounts.dashboard_ready import _spell_rows
    from character_build.build import load_build

    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    build = load_build(character)
    with django_assert_max_num_queries(2):
        assert _spell_rows(club, character, build)
