"""Tests of the spell pick notice on the character sheet."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from spells import pick_service
from spells.models import Spell
from spells.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U877")]

NOTICE = "You have spells to choose"


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


def _sheet(client, club, character):
    return client.get(reverse("characters:detail", args=[club.slug, character.pk]))


def _spells(club, cls, cantrips=0, spells=0):
    out = []
    for n in range(cantrips):
        out.append(Spell.objects.create(club=club, name=f"C{n}", level=0, edition="2024"))
    for n in range(spells):
        out.append(Spell.objects.create(club=club, name=f"S{n}", level=1, edition="2024"))
    for spell in out:
        spell.classes.add(cls)
    return out


def _class_without_limits(club, name, progression):
    cls = factories._class(club, name, "2024")
    factories._spellcasting(
        club, cls, "intelligence", progression, {"columns": [], "rows": []}, edition="2024"
    )
    return cls


def test_new_caster_sees_the_notice_with_the_choose_url(club, player, owner, login):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    _spells(club, wizard, cantrips=3, spells=6)
    html = _sheet(login(player), club, character).content.decode()
    assert NOTICE in html
    assert reverse("spells:choose", args=[club.slug, character.pk]) in html


def test_notice_goes_after_the_picks_and_returns_on_level_up(club, player, owner, login):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    found = _spells(club, wizard, cantrips=4, spells=7)
    key = f"class-{wizard.pk}"
    new = [(key, "cantrip" if s.level == 0 else "spell", s.pk) for s in found]
    pick_service.choose(character, [n for n in new if n[1] == "cantrip"][:3], by=owner)
    pick_service.choose(character, [n for n in new if n[1] == "spell"][:6], by=owner)
    assert NOTICE not in _sheet(login(player), club, character).content.decode()
    character.level = 4
    character.save()
    assert NOTICE in _sheet(login(player), club, character).content.decode()


def test_no_notice_without_a_pickable_spell(club, player, owner, login):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    assert NOTICE not in _sheet(login(player), club, character).content.decode()


def test_no_notice_when_every_spell_is_picked(club, player, owner, login):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    found = _spells(club, wizard, cantrips=1)
    pick_service.choose(character, [(f"class-{wizard.pk}", "cantrip", found[0].pk)], by=owner)
    assert NOTICE not in _sheet(login(player), club, character).content.decode()


def test_source_with_slots_and_no_limit_shows_until_one_pick(club, player, owner, login):
    cls = _class_without_limits(club, "Bard", "full_caster")
    character = factories.caster(club, owner, [(cls, 3)])
    found = _spells(club, cls, spells=2)
    assert NOTICE in _sheet(login(player), club, character).content.decode()
    pick_service.choose(character, [(f"class-{cls.pk}", "spell", found[0].pk)], by=owner)
    assert NOTICE not in _sheet(login(player), club, character).content.decode()


def test_source_without_slots_and_no_limit_never_shows(club, player, owner, login):
    cls = _class_without_limits(club, "Mystic", "no_slots")
    character = factories.caster(club, owner, [(cls, 3)])
    _spells(club, cls, spells=2)
    assert NOTICE not in _sheet(login(player), club, character).content.decode()


def test_other_member_sees_no_notice_and_a_gm_does(
    club, player, owner, other_player, game_master, login
):
    wizard = factories.wizard_class(club)
    character = factories.caster(club, owner, [(wizard, 3)])
    _spells(club, wizard, cantrips=3, spells=6)
    assert NOTICE not in _sheet(login(other_player), club, character).content.decode()
    assert NOTICE in _sheet(login(game_master), club, character).content.decode()
