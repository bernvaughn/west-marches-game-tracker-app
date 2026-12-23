"""Spell swap offers opened by a class level up."""

import pytest

from accounts.models import Membership
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, OptionFeature, Subclass
from player_characters import classes
from spells import swaps
from spells.models import CharacterSpell, Spell, SpellSwapOffer
from spells.tests import factories

pytestmark = pytest.mark.django_db

TABLE = {
    "columns": ["Cantrips", "Prepared Spells"],
    "rows": [{"level": 1, "values": ["2", "2"]}],
}
KNOWN = {
    "columns": ["Cantrips Known", "Spells Known"],
    "rows": [{"level": 1, "values": ["2", "2"]}],
}


@pytest.fixture
def owner(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def by(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


def make_class(club, name, kind, edition="2024", table=TABLE):
    cls = CharacterClass.objects.create(club=club, name=name, edition=edition, hit_die=8)
    factories._spellcasting(club, cls, "charisma", kind, table, edition=edition)
    return cls


def pick(club, hero, source_key, name, level):
    spell = Spell.objects.create(club=club, name=name, level=level, edition=hero.rules_edition)
    list_name = "cantrip" if level == 0 else "spell"
    CharacterSpell.objects.create(
        character=hero, spell=spell, source_key=source_key, list=list_name
    )


def offers(hero):
    found = SpellSwapOffer.objects.filter(character=hero)
    return sorted((o.class_level, o.pool) for o in found)


def level_up(hero, cls, to, by):
    return classes.level_up(hero, to_level=to, classes=[None] * (to - hero.level), by=by)


def run(club, owner, by, name, kind, edition="2024", table=TABLE, picks=(0, 1)):
    cls = make_class(club, name, kind, edition, table)
    hero = factories.caster(club, owner, [(cls, 3)], charisma=14)
    for i, level in enumerate(picks):
        pick(club, hero, f"class-{cls.pk}", f"Spell {i}", level)
    level_up(hero, cls, 4, by)
    return hero


CASES = [
    ("2024 third caster", "Fighter", "third_caster", "2024", TABLE, [(4, "any")]),
    ("2024 warlock", "Warlock", "pact_magic", "2024", TABLE, [(4, "cantrip"), (4, "spell")]),
    ("2024 cleric", "Cleric", "full_caster", "2024", TABLE, [(4, "cantrip")]),
    ("2024 druid", "Druid", "full_caster", "2024", TABLE, [(4, "cantrip")]),
    ("2024 wizard", "Wizard", "full_caster", "2024", TABLE, []),
    ("2024 bard", "Bard", "full_caster", "2024", TABLE, [(4, "cantrip"), (4, "spell")]),
    ("2024 paladin", "Paladin", "half_caster", "2024", TABLE, []),
    ("2024 no slots", "Mystic", "no_slots", "2024", TABLE, []),
    ("2014 known", "Sorcerer", "full_caster", "2014", KNOWN, [(4, "spell")]),
    ("2014 prepared", "Cleric", "full_caster", "2014", TABLE, []),
]


@pytest.mark.story("U883")
@pytest.mark.parametrize("label,name,kind,edition,table,expected", CASES)
def test_rule_table(club, owner, by, label, name, kind, edition, table, expected):
    hero = run(club, owner, by, name, kind, edition, table)
    assert offers(hero) == sorted(expected), label
    assert all(o.state == "open" for o in SpellSwapOffer.objects.filter(character=hero))


@pytest.mark.story("U883")
def test_each_level_gained_gets_an_offer(club, owner, by):
    cls = make_class(club, "Warlock", "pact_magic")
    hero = factories.caster(club, owner, [(cls, 3)], charisma=14)
    pick(club, hero, f"class-{cls.pk}", "A", 0)
    pick(club, hero, f"class-{cls.pk}", "B", 1)
    level_up(hero, cls, 5, by)
    assert offers(hero) == [(4, "cantrip"), (4, "spell"), (5, "cantrip"), (5, "spell")]


@pytest.mark.story("U883")
def test_pool_needs_a_pick_in_its_list(club, owner, by):
    hero = run(club, owner, by, "Warlock", "pact_magic", picks=(0,))
    assert offers(hero) == [(4, "cantrip")]


@pytest.mark.story("U883")
def test_no_pick_means_no_offer(club, owner, by):
    hero = run(club, owner, by, "Warlock", "pact_magic", picks=())
    assert offers(hero) == []


@pytest.mark.story("U883")
def test_a_correction_opens_no_offer(club, owner, by):
    cls = make_class(club, "Warlock", "pact_magic")
    hero = factories.caster(club, owner, [(cls, 3)], charisma=14)
    pick(club, hero, f"class-{cls.pk}", "A", 0)
    classes.set_class_levels(hero, {None: 5}, by=by)
    assert offers(hero) == []


@pytest.mark.story("U883")
def test_a_repeat_creates_no_second_offer(club, owner, by):
    cls = make_class(club, "Warlock", "pact_magic")
    hero = factories.caster(club, owner, [(cls, 3)], charisma=14)
    pick(club, hero, f"class-{cls.pk}", "A", 0)
    row = level_up(hero, cls, 4, by)
    swaps.on_level_change(hero, before={cls.pk: 3}, after={cls.pk: 4}, by=by, row=row)
    assert offers(hero) == [(4, "cantrip")]


@pytest.mark.story("U883")
def test_a_feat_source_gets_no_offer(club, owner):
    source = swaps.casting.CastingSource(
        "feat-1", "Magic Initiate", None, "full_caster", None, 4, None
    )
    assert swaps.pools(source, None) == []


@pytest.mark.story("U883")
def test_subclass_caster_gets_an_offer(club, owner, by):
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
        level_table={"columns": ["Cantrips"], "rows": [{"level": 3, "values": ["2"]}]},
        effects=normalize(
            [{"target": "spellcasting", "key": "intelligence", "amount": "third_caster"}]
        ),
    )
    hero = factories.caster(club, owner, [(fighter, 3)], intelligence=16)
    CharacterChoice.objects.create(character=hero, feature=slot, slot=0, subclass=knight)
    pick(club, hero, f"class-{fighter.pk}", "A", 0)
    level_up(hero, fighter, 4, by)
    assert offers(hero) == [(4, "any")]
    assert SpellSwapOffer.objects.get().source_label == "Fighter"


@pytest.mark.story("U883")
def test_manager_is_club_scoped(club, other_club, owner, by):
    hero = run(club, owner, by, "Warlock", "pact_magic")
    assert SpellSwapOffer.objects.for_club(club).count() == 2
    assert SpellSwapOffer.objects.for_club(other_club).count() == 0
    assert hero.spell_swap_offers.count() == 2
