"""Contract tests for the spells app: models, effects, casting, numbers and picks."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from accounts.models import Club, Membership
from character_build import adjustments, numbers
from character_build.build import load_build
from character_options import effects, spell_slots
from character_options.models import Feat
from spells import casting, picks
from spells.models import CharacterSpell, Spell, clean_classes, damage_dice_error
from spells.tests import factories

pytestmark = pytest.mark.django_db


@pytest.fixture
def club_x(club):
    return club


@pytest.fixture
def owner_m(club, player):
    return Membership.objects.get(user=player, club=club)


@pytest.fixture
def gm_m(club, game_master):
    return Membership.objects.get(user=game_master, club=club)


def _numbers(character):
    return numbers.sheet_numbers(character)


@pytest.mark.story("U747")
def test_spell_with_name_and_level_saves(club_x):
    spell = Spell(club=club_x, name="Mage Hand", level=0)
    spell.full_clean()
    spell.save()
    assert Spell.objects.get(pk=spell.pk).school == ""


@pytest.mark.story("U747")
@pytest.mark.parametrize(
    "field,value",
    [
        ("damage_dice", "9d7"),
        ("damage_dice", "41d6"),
        ("damage_dice", "fire"),
        ("scaling_table", {"columns": ["x"]}),
        ("save_ability", "luck"),
    ],
)
def test_bad_spell_fields_fail_clean(club_x, field, value):
    spell = Spell(club=club_x, name="Bad", level=1, **{field: value})
    with pytest.raises(ValidationError):
        spell.full_clean()


@pytest.mark.story("U747")
def test_table_needs_scaling_by(club_x):
    table = {"columns": ["Damage"], "rows": [{"level": 5, "values": ["2d10"]}]}
    with pytest.raises(ValidationError) as caught:
        Spell(club=club_x, name="Bad", level=1, scaling_table=table).full_clean()
    assert "scaling_by" in caught.value.error_dict


@pytest.mark.story("U747")
def test_big_dice_pass(club_x):
    for text in ("8d6", "10d6+40", "8D6 + 2"):
        spell = Spell(club=club_x, name="X", level=3, damage_dice=text)
        spell.full_clean()
    assert spell.damage_dice == "8d6+2"
    assert damage_dice_error("") is None


@pytest.mark.story("U747")
def test_class_of_another_club_fails(club_x):
    other = Club.objects.create(name="Other", slug="other")
    mine = factories.wizard_class(club_x)
    theirs = factories.wizard_class(other)
    clean_classes(club_x, [mine])
    with pytest.raises(ValidationError):
        clean_classes(club_x, [theirs])


@pytest.mark.story("U747")
def test_name_is_unique_per_edition_in_any_case(club_x):
    Spell.objects.create(club=club_x, name="Fireball", level=3, edition="2024")
    Spell.objects.create(club=club_x, name="Fireball", level=3, edition="2014")
    with pytest.raises(IntegrityError), transaction.atomic():
        Spell.objects.create(club=club_x, name="FIREBALL", level=3, edition="2024")


@pytest.mark.story("U748")
def test_spellcasting_effects_validate_and_describe():
    feature = [
        {"id": "e1", "target": "spellcasting", "key": "intelligence", "amount": "full_caster"}
    ]
    assert effects.effect_errors(effects.normalize(feature), source_kind="feature") == []
    assert effects.describe(feature[0]) == "Spellcasting ability Intelligence, full caster"
    magic_initiate = [
        {
            "id": "e1",
            "target": "spellcasting",
            "key": "choice",
            "choose": {"count": 1, "from": ["intelligence", "wisdom", "charisma"]},
            "amount": "no_slots",
        }
    ]
    assert effects.effect_errors(effects.normalize(magic_initiate), source_kind="feat") == []
    assert effects.describe(effects.normalize(magic_initiate)[0]) == (
        "Spellcasting ability: Intelligence, Wisdom or Charisma, no slots"
    )


@pytest.mark.story("U748")
@pytest.mark.parametrize(
    "effect",
    [
        {"target": "ac", "amount": "full_caster"},
        {"target": "spellcasting", "key": "wisdom", "amount": "fixed", "value": 1},
        {"target": "spell_attack", "key": "wisdom", "amount": "fixed", "value": 1},
        {"target": "spellcasting", "key": "wisdom", "amount": "pact_magic", "condition": "armor"},
    ],
)
def test_bad_spellcasting_effects_fail(effect):
    assert effects.effect_errors(effects.normalize([effect]), source_kind="feat")


@pytest.mark.story("U748")
def test_number_targets_take_blank_key_and_describe():
    ok = effects.normalize([{"target": "spell_slots", "amount": "fixed", "value": 1}])
    assert effects.effect_errors(ok, source_kind="feat") == []
    assert effects.describe(ok[0]) == "Spell slots +1"
    keyed = effects.normalize(
        [{"target": "spell_slots", "key": "3", "amount": "fixed", "value": 1}]
    )
    assert effects.describe(keyed[0]) == "Level 3 slots +1"


@pytest.mark.story("U748")
def test_pact_slots_table():
    assert spell_slots.PACT_SLOTS[1] == (1, 1)
    assert spell_slots.PACT_SLOTS[3] == (2, 2)
    assert spell_slots.PACT_SLOTS[11] == (3, 5)
    assert spell_slots.PACT_SLOTS[20] == (4, 5)


@pytest.mark.story("U748")
def test_caster_levels():
    full, half, third = "full_caster", "half_caster", "third_caster"
    assert spell_slots.single_class_caster_level(full, 5, "2024") == 5
    assert spell_slots.single_class_caster_level(half, 1, "2024") == 1
    assert spell_slots.single_class_caster_level(half, 1, "2014") == 0
    assert spell_slots.single_class_caster_level(half, 2, "2014") == 1
    assert spell_slots.single_class_caster_level(half, 5, "2024") == 3
    assert spell_slots.single_class_caster_level(third, 2, "2024") == 0
    assert spell_slots.single_class_caster_level(third, 7, "2024") == 3
    assert spell_slots.single_class_caster_level("pact_magic", 5, "2024") == 0
    assert spell_slots.multiclass_caster_level([(full, 3), (half, 3)], "2024") == 5
    assert spell_slots.multiclass_caster_level([(full, 3), (half, 3)], "2014") == 4
    assert spell_slots.multiclass_caster_level([(full, 1), (third, 6)], "2024") == 3


@pytest.mark.story("U748")
def test_wizard_5_sources_counts_slots(club_x, owner_m):
    character = factories.caster(club_x, owner_m, [(factories.wizard_class(club_x), 5)])
    (source,) = casting.sources(character)
    assert (source.label, source.ability, source.progression) == (
        "Wizard",
        "intelligence",
        "full_caster",
    )
    assert source.key == f"class-{source.class_id}"
    assert casting.counts(source) == (4, 9)
    result = casting.slots(character)
    assert result.levels == (4, 3, 2, 0, 0, 0, 0, 0, 0)
    assert result.caster_level == 5
    assert casting.max_spell_level(source) == 3


@pytest.mark.story("U748")
@pytest.mark.parametrize(
    "edition,level,expected",
    [("2024", 1, (2, 0)), ("2014", 1, (0, 0)), ("2024", 2, (2, 0)), ("2014", 2, (2, 0))],
)
def test_paladin_slots(club_x, owner_m, edition, level, expected):
    character = factories.caster(
        club_x, owner_m, [(factories.paladin_class(club_x, edition), level)]
    )
    sources = casting.sources(character)
    if not sources:
        assert (edition, level) == ("2014", 1)
        return
    assert casting.slots(character).levels[:2] == expected
    assert casting.counts(sources[0])[0] is None


@pytest.mark.story("U748")
def test_wizard_3_paladin_2_multiclass(club_x, owner_m):
    wizard = factories.wizard_class(club_x)
    paladin = factories.paladin_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 3), (paladin, 2)])
    assert [s.label for s in casting.sources(character)] == ["Wizard", "Paladin"]
    result = casting.slots(character)
    assert result.caster_level == 4
    assert result.levels == (4, 3, 0, 0, 0, 0, 0, 0, 0)


@pytest.mark.story("U748")
def test_warlock_3_pact(club_x, owner_m):
    character = factories.caster(club_x, owner_m, [(factories.warlock_class(club_x), 3)])
    (source,) = casting.sources(character)
    result = casting.slots(character)
    assert result.pact == (2, 2)
    assert result.levels == (0,) * 9
    assert casting.max_spell_level(source) == 2
    assert casting.counts(source) == (2, 4)


@pytest.mark.story("U748")
def test_magic_initiate_choice_makes_a_source(club_x, owner_m):
    from character_build import choices
    from character_build.tests.hp_factories import _fighter
    from character_options.models import OptionFeature

    fighter = _fighter(club_x)
    character = factories.caster(club_x, owner_m, [(fighter, 4)], intelligence=10, wisdom=16)
    assert casting.sources(character) == []
    slot = OptionFeature.objects.create(
        club=club_x,
        character_class=fighter,
        name="Origin feat",
        level=1,
        choice_kind="feat",
        choice_count=1,
        choice_from=["general"],
    )
    initiate = Feat.objects.create(
        club=club_x,
        name="Magic Initiate",
        effects=effects.normalize(
            [
                {
                    "target": "spellcasting",
                    "key": "choice",
                    "choose": {"count": 1, "from": ["intelligence", "wisdom", "charisma"]},
                    "amount": "no_slots",
                }
            ]
        ),
    )
    choices.record_pick(character, slot, 0, initiate, "", None)
    (source,) = casting.sources(character)
    assert (source.key, source.ability) == (f"feat-{initiate.pk}", None)
    assert numbers.pending_sources(load_build(character))
    choices.record_pick(character, slot, 0, initiate, "", None, parts={"e1": ["wisdom"]})
    (source,) = casting.sources(character)
    assert source.ability == "wisdom"
    assert _numbers(character)[("spell_attack", source.key)].total == 2 + 3


@pytest.mark.story("U752")
def test_wizard_5_numbers(club_x, owner_m):
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 5)], intelligence=18)
    key = f"class-{wizard.pk}"
    attack = _numbers(character)[("spell_attack", key)]
    assert attack.total == 7
    assert attack.label == "Spell attack (Wizard)"
    assert attack.base.label == "Proficiency bonus + Intelligence modifier"
    assert _numbers(character)[("spell_dc", key)].total == 15
    assert _numbers(character)[("cantrips_known", key)].total == 4
    assert _numbers(character)[("spells_prepared", key)].total == 9
    assert _numbers(character)[("spell_slots", "3")].total == 2
    assert ("spell_slots", "4") not in _numbers(character)
    assert ("pact_slots", "") not in _numbers(character)


@pytest.mark.story("U752")
def test_blank_score_gives_a_dash(club_x, owner_m):
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 5)])
    assert _numbers(character)[("spell_attack", f"class-{wizard.pk}")].total is None


@pytest.mark.story("U752")
def test_effect_on_blank_key_counts_on_every_source(club_x, owner_m):
    wizard = factories.wizard_class(club_x)
    paladin = factories.paladin_class(club_x)
    character = factories.caster(
        club_x, owner_m, [(wizard, 3), (paladin, 2)], intelligence=16, charisma=14
    )
    from character_options.models import OptionFeature

    OptionFeature.objects.create(
        club=club_x,
        character_class=wizard,
        name="Focus",
        level=1,
        effects=effects.normalize([{"target": "spell_attack", "amount": "fixed", "value": 1}]),
    )
    shown = _numbers(character)
    assert shown[("spell_attack", f"class-{wizard.pk}")].total == 3 + 3 + 1
    assert shown[("spell_attack", f"class-{paladin.pk}")].total == 3 + 2 + 1


@pytest.mark.story("U752")
def test_adjustment_on_a_source_key(club_x, owner_m):
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 5)], intelligence=18)
    key = f"class-{wizard.pk}"
    adjustments.set_adjustment(character, "spell_attack", key, 2, "Wand", by=owner_m)
    number = _numbers(character)[("spell_attack", key)]
    assert number.total == 9
    assert number.adjustment.amount == 2


@pytest.mark.story("U752")
def test_fighter_has_no_spell_numbers(club_x, owner_m):
    from character_build.tests.hp_factories import _fighter

    character = factories.caster(club_x, owner_m, [(_fighter(club_x), 5)], intelligence=18)
    assert not [k for k in _numbers(character) if k[0].startswith(("spell", "pact", "cantrip"))]


@pytest.mark.story("U754")
def test_own_number(club_x, owner_m):
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 5)], intelligence=18)
    (source,) = casting.sources(character)
    shown = _numbers(character)
    assert casting.own_number(factories.fire_bolt(club_x), source, shown) == "+7 to hit"
    assert casting.own_number(factories.fireball(club_x), source, shown) == "DC 15 Dexterity save"
    plain = Spell.objects.create(club=club_x, name="Light", level=0)
    assert casting.own_number(plain, source, shown) == ""


@pytest.mark.story("U755")
def test_picks_queries(club_x, owner_m, django_assert_num_queries):
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 5)])
    spell = factories.fire_bolt(club_x)
    CharacterSpell.objects.create(
        character=character, spell=spell, source_key=f"class-{wizard.pk}", list="cantrip"
    )
    with django_assert_num_queries(1):
        found = picks.for_character(character)
    assert [p.spell.name for p in found] == ["Fire Bolt"]
    with django_assert_num_queries(1):
        counts = picks.counts_for([character])
    assert counts == {character.pk: {(f"class-{wizard.pk}", "cantrip"): 1}}


@pytest.mark.story("U755")
def test_available_filters(club_x, owner_m):
    wizard = factories.wizard_class(club_x)
    cleric = factories.paladin_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 5)])
    (source,) = casting.sources(character)
    bolt, ball = factories.fire_bolt(club_x), factories.fireball(club_x)
    ball.classes.add(wizard)
    high = Spell.objects.create(club=club_x, name="Meteor Swarm", level=9, edition="2024")
    other = Spell.objects.create(club=club_x, name="Smite", level=1, edition="2024")
    other.classes.add(cleric)
    old = Spell.objects.create(club=club_x, name="Old", level=1, edition="2014")
    off = Spell.objects.create(club=club_x, name="Off", level=1, is_active=False)
    assert list(picks.available(character, source, "cantrip")) == [bolt]
    assert list(picks.available(character, source, "spell")) == [ball]
    assert high not in picks.available(character, source, "spell")
    assert not {other, old, off} & set(picks.available(character, source, "spell"))


@pytest.mark.story("U756")
def test_can_add_and_remove(club_x, owner_m, gm_m):
    wizard = factories.wizard_class(club_x)
    character = factories.caster(club_x, owner_m, [(wizard, 5)])
    (source,) = casting.sources(character)
    assert picks.can_add(owner_m, character, source, "cantrip")
    assert picks.can_add(gm_m, character, source, "cantrip")
    spells = [Spell.objects.create(club=club_x, name=f"C{n}", level=0) for n in range(4)]
    rows = [
        CharacterSpell.objects.create(
            character=character, spell=s, source_key=source.key, list="cantrip", by=owner_m
        )
        for s in spells
    ]
    assert not picks.can_add(owner_m, character, source, "cantrip")
    assert picks.can_add(gm_m, character, source, "cantrip")
    row = rows[0]
    assert picks.can_remove(owner_m, row)
    assert picks.can_remove(gm_m, row)
    later = timezone.now() + timedelta(hours=25)
    assert not picks.can_remove(owner_m, row, now=later)
    assert picks.can_remove(gm_m, row, now=later)
    assert not picks.can_remove(None, row)


@pytest.mark.story("U755")
def test_stub_urls_reverse_and_answer_404(client, club_x, owner_m):
    character = factories.caster(club_x, owner_m, [(factories.wizard_class(club_x), 1)])
    client.force_login(owner_m.user)
    for name, args in (
        ("choose", [club_x.slug, character.pk]),
        ("history", [club_x.slug, character.pk]),
        ("remove", [club_x.slug, character.pk, 1]),
    ):
        assert client.get(reverse(f"spells:{name}", args=args)).status_code == 404


@pytest.mark.story("U754")
def test_summary_template_renders(club_x):
    ball = factories.fireball(club_x)
    html = render_to_string("spells/_spell_summary.html", {"spell": ball})
    assert "Level 3, Evocation" in html
    assert "V, S, M (a ball of bat guano and sulfur)" in html
    assert "Your number" not in html
    html = render_to_string("spells/_spell_summary.html", {"spell": ball, "own_number": "DC 15"})
    assert "DC 15" in html
