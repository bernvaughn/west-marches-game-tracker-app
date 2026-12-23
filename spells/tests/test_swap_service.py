"""Tests of the spell swap service."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Membership
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, OptionFeature, Subclass
from spells import swaps
from spells.models import CharacterSpell, CharacterSpellChange, Spell, SpellSwapOffer
from spells.tests import factories
from spells.tests.test_swap_offers import level_up, make_class

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def gm(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


def spell(club, name, level):
    return Spell.objects.create(club=club, name=name, level=level, edition="2024")


def pick(hero, key, sp, owner, hours=25):
    return CharacterSpell.objects.create(
        character=hero,
        spell=sp,
        source_key=key,
        list="cantrip" if sp.level == 0 else "spell",
        by=owner,
        at=timezone.now() - timedelta(hours=hours),
    )


@pytest.fixture
def setup(club, owner, gm):
    cls = make_class(club, "Fighter", "third_caster")
    hero = factories.caster(club, owner, [(cls, 3)], charisma=14)
    key = f"class-{cls.pk}"
    bolt, spark = spell(club, "Fire Bolt", 0), spell(club, "Spark", 0)
    shield, bless = spell(club, "Shield", 1), spell(club, "Bless", 1)
    old_cantrip = pick(hero, key, bolt, owner)
    old_spell = pick(hero, key, shield, owner)
    level_up(hero, cls, 4, gm)
    offer = SpellSwapOffer.objects.get(character=hero)
    return hero, offer, old_cantrip, old_spell, spark, bless, cls


@pytest.mark.story("U883")
def test_owner_swaps_an_old_pick(club, owner, setup):
    hero, offer, old_cantrip, _old_spell, spark, _bless, _cls = setup
    swaps.swap(offer, old_cantrip, spark.pk, by=owner)
    assert not CharacterSpell.objects.filter(pk=old_cantrip.pk).exists()
    new = CharacterSpell.objects.get(character=hero, spell=spark)
    assert (new.list, new.by, new.source_key) == ("cantrip", owner, offer.source_key)
    removed = CharacterSpellChange.objects.get(character=hero, action="removed")
    added = CharacterSpellChange.objects.get(character=hero, action="added")
    assert removed.note == "Swapped for Spark at Fighter level 4"
    assert added.note == "Swapped in for Fire Bolt at Fighter level 4"
    assert removed.by == added.by == owner and removed.at == added.at == new.at
    offer.refresh_from_db()
    assert (offer.state, offer.closed_by, offer.removed_name, offer.added_name) == (
        "used",
        owner,
        "Fire Bolt",
        "Spark",
    )
    assert offer.closed_at == new.at


@pytest.mark.story("U883")
def test_second_swap_is_refused(owner, setup):
    _hero, offer, old_cantrip, old_spell, spark, bless, _cls = setup
    swaps.swap(offer, old_spell, bless.pk, by=owner)
    with pytest.raises(ValidationError, match="already used the swap"):
        swaps.swap(offer, old_cantrip, spark.pk, by=owner)
    with pytest.raises(ValidationError, match="already used the swap"):
        swaps.skip(offer, by=owner)


@pytest.mark.story("U883")
def test_stranger_is_refused(club, other_player, setup):
    _hero, offer, old_cantrip, _s, spark, _b, _c = setup
    other = Membership.objects.get(user=other_player, club=club)
    with pytest.raises(ValidationError, match="cannot choose"):
        swaps.swap(offer, old_cantrip, spark.pk, by=other)
    with pytest.raises(ValidationError, match="cannot choose"):
        swaps.skip(offer, by=other)
    assert SpellSwapOffer.objects.get(pk=offer.pk).state == "open"


@pytest.mark.story("U883")
def test_gm_may_swap(gm, setup):
    _hero, offer, old_cantrip, _s, spark, _b, _c = setup
    swaps.swap(offer, old_cantrip, spark.pk, by=gm)
    assert SpellSwapOffer.objects.get(pk=offer.pk).closed_by == gm


@pytest.mark.story("U883")
def test_across_lists_and_off_list_are_refused(club, owner, setup):
    hero, offer, old_cantrip, old_spell, spark, bless, cls = setup
    with pytest.raises(ValidationError, match="not on the list"):
        swaps.swap(offer, old_cantrip, bless.pk, by=owner)
    with pytest.raises(ValidationError, match="not on the list"):
        swaps.swap(offer, old_spell, spark.pk, by=owner)
    fire = spell(club, "Fireball", 3)
    other = CharacterClass.objects.create(club=club, name="Wizard", edition="2024", hit_die=6)
    fire.classes.add(other)
    with pytest.raises(ValidationError, match="not on the list"):
        swaps.swap(offer, old_spell, fire.pk, by=owner)
    with pytest.raises(ValidationError, match="already picked"):
        swaps.swap(offer, old_spell, old_spell.spell_id, by=owner)
    assert SpellSwapOffer.objects.get(pk=offer.pk).state == "open"


@pytest.mark.story("U883")
def test_skip_closes_the_offer(owner, setup):
    _hero, offer, *_rest = setup
    swaps.skip(offer, by=owner)
    offer.refresh_from_db()
    assert (offer.state, offer.closed_by) == ("skipped", owner)
    assert offer.closed_at is not None


@pytest.mark.story("U883")
def test_open_offers_and_options(setup):
    hero, offer, old_cantrip, old_spell, spark, bless, _cls = setup
    assert list(swaps.open_offers(hero)) == [offer]
    old, new = swaps.options(hero, offer)
    assert {p.pk for p in old} == {old_cantrip.pk, old_spell.pk}
    assert [s.name for s in new["cantrip"]] == ["Spark"]
    assert [s.name for s in new["spell"]] == ["Bless"]


@pytest.mark.story("U883")
def test_arcane_trickster_keeps_mage_hand(club, owner, gm):
    fighter = CharacterClass.objects.create(club=club, name="Rogue", edition="2024", hit_die=8)
    slot = OptionFeature.objects.create(
        club=club,
        character_class=fighter,
        name="Rogue Subclass",
        level=3,
        edition="2024",
        choice_kind="subclass",
    )
    trick = Subclass.objects.create(
        club=club, character_class=fighter, name="ARCANE trickster", edition="2024"
    )
    OptionFeature.objects.create(
        club=club,
        subclass=trick,
        name="Spellcasting",
        level=3,
        edition="2024",
        level_table={"columns": ["Cantrips"], "rows": [{"level": 3, "values": ["2"]}]},
        effects=normalize(
            [{"target": "spellcasting", "key": "intelligence", "amount": "third_caster"}]
        ),
    )
    hero = factories.caster(club, owner, [(fighter, 3)], intelligence=16)
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, subclass=trick)
    key = f"class-{fighter.pk}"
    hand = pick(hero, key, spell(club, "Mage Hand", 0), owner)
    light = pick(hero, key, spell(club, "Light", 0), owner)
    spark = spell(club, "Spark", 0)
    level_up(hero, fighter, 4, gm)
    offer = SpellSwapOffer.objects.get(character=hero)
    old, _new = swaps.options(hero, offer)
    assert [p.pk for p in old] == [light.pk]
    with pytest.raises(ValidationError, match="Mage Hand"):
        swaps.swap(offer, hand, spark.pk, by=owner)
    swaps.swap(offer, light, spark.pk, by=owner)
