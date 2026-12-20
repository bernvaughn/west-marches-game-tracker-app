"""A subclass can cast from another class's spell list."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, OptionFeature, Subclass
from spells import casting, picks
from spells.models import CharacterSpell, Spell
from spells.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(club, player):
    owner = Membership.objects.get(user=player, club=club)
    wizard = factories.wizard_class(club)
    fighter = CharacterClass.objects.create(club=club, name="Fighter", edition="2024", hit_die=10)
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Fighter Subclass",
        level=3,
        edition="2024",
        choice_kind="subclass",
    )
    knight = Subclass.objects.create(
        club=club, character_class=fighter, name="Eldritch Knight", edition="2024"
    )
    OptionFeature.objects.create(
        club=club,
        subclass=knight,
        name="Spellcasting",
        level=3,
        edition="2024",
        level_table={
            "columns": ["Cantrips", "Prepared Spells"],
            "rows": [{"level": 3, "values": ["2", "3"]}],
        },
        effects=normalize(
            [{"target": "spellcasting", "key": "intelligence", "amount": "third_caster"}]
        ),
    )
    bolt = factories.fire_bolt(club)
    bolt.classes.add(wizard)
    hero = factories.caster(club, owner, [(fighter, 3)], intelligence=16)
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, subclass=knight)
    return hero, fighter, wizard, knight, bolt


@pytest.mark.story("U776")
def test_subclass_list_offers_and_saves_wizard_spell(club, setup, player, login):
    hero, fighter, wizard, knight, bolt = setup
    knight.spell_list_class = wizard
    knight.save()
    source = casting.sources(hero)[0]
    assert source.class_id == fighter.pk
    assert source.list_class_id == wizard.pk
    client = login(player)
    url = reverse("spells:choose", args=[club.slug, hero.pk])
    page = client.get(url)
    assert page.status_code == 200
    assert bolt.name in page.content.decode()

    response = client.post(url, {f"pick-{source.key}-cantrip": [bolt.pk], "action": "confirm"})
    assert response.status_code == 302
    assert CharacterSpell.objects.filter(character=hero, spell=bolt, source_key=source.key).exists()


@pytest.mark.story("U776")
def test_no_spell_list_keeps_class_list(setup):
    hero, fighter, _wizard, _knight, _bolt = setup
    source = casting.sources(hero)[0]
    assert source.list_class_id == fighter.pk
    assert not picks.available(hero, source, "cantrip")
    assert Spell.objects.count() == 1
