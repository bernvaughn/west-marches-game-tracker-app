"""Slice B of admin club scoping: character build and sheet records."""

from types import SimpleNamespace

import pytest

from accounts.models import Membership, User
from achievements.models import AchievementState
from character_ac.models import AcChange, CharacterAc, WornItem
from character_build.models import (
    AbilityRoll,
    AbilityScoreChange,
    CharacterChoice,
    CharacterChoiceChange,
    ClubAbilityRules,
    DeferredChoice,
    HitPointChange,
    HitPointLevel,
    HitPointRule,
    NewCharacterRoll,
    NumberAdjustment,
    NumberAdjustmentChange,
    ProficiencyMark,
)
from character_options.models import CharacterClass, FeatureOption, OptionFeature
from core.tests.admin_club_scope import assert_club_scoped
from items.models import Item
from player_characters.models import (
    Character,
    CharacterStatusChange,
    FavoriteItem,
    ItemNote,
    JunkMark,
    SelectedCharacter,
)
from spells.models import CharacterSpell, CharacterSpellChange, FeatureSpell, Spell, SpellSwapOffer

pytestmark = [pytest.mark.django_db, pytest.mark.story("U1052")]


def _ctx(club, tag):
    """Make the parents a row in ``club`` needs; ``tag`` keeps names unique."""
    user = User.objects.create_user(f"{tag}@example.com", password="pw", display_name=tag)
    membership = Membership.objects.create(user=user, club=club)
    character = Character.objects.create(club=club, owner=membership, name=f"Hero {tag}")
    char_class = CharacterClass.objects.create(club=club, name=f"Class {tag}")
    return SimpleNamespace(
        club=club,
        membership=membership,
        character=character,
        item=Item.objects.create(club=club, name=f"Rope {tag}", value_cp=100),
        feature=OptionFeature.objects.create(
            club=club, name=f"Feature {tag}", character_class=char_class
        ),
        spell=Spell.objects.create(club=club, name=f"Spell {tag}", level=1),
        char_class=char_class,
    )


def _by_character(model, **extra):
    return lambda c: model.objects.create(character=c.character, **extra)


BUILDERS = {
    "AchievementState": lambda c: AchievementState.objects.get_or_create(character=c.character)[0],
    "AcChange": _by_character(AcChange, kind="worn"),
    "CharacterAc": lambda c: CharacterAc.objects.create(character=c.character),
    "WornItem": lambda c: WornItem.objects.create(character=c.character, item=c.item, role="body"),
    "AbilityRoll": _by_character(AbilityRoll, formula="4d6"),
    "AbilityScoreChange": _by_character(AbilityScoreChange, action="set"),
    "CharacterChoice": lambda c: CharacterChoice.objects.create(
        character=c.character, feature=c.feature
    ),
    "CharacterChoiceChange": lambda c: CharacterChoiceChange.objects.create(
        character=c.character, feature=c.feature, action="chosen"
    ),
    "ClubAbilityRules": lambda c: ClubAbilityRules.objects.create(club=c.club),
    "DeferredChoice": lambda c: DeferredChoice.objects.create(
        character=c.character, feature=c.feature
    ),
    "HitPointChange": _by_character(HitPointChange, action="set"),
    "HitPointLevel": lambda c: HitPointLevel.objects.create(
        character=c.character, character_class=c.char_class, class_level=1, method="average"
    ),
    "HitPointRule": lambda c: HitPointRule.objects.create(club=c.club),
    "NewCharacterRoll": lambda c: NewCharacterRoll.objects.create(
        membership=c.membership, formula="4d6"
    ),
    "NumberAdjustment": _by_character(NumberAdjustment, target="ac", amount=1, note="x"),
    "NumberAdjustmentChange": _by_character(NumberAdjustmentChange, target="ac", action="add"),
    "ProficiencyMark": _by_character(ProficiencyMark, kind="skill", key="stealth"),
    "FeatureOption": lambda c: FeatureOption.objects.create(feature=c.feature, name="Option"),
    "OptionFeature": lambda c: c.feature,
    "CharacterStatusChange": _by_character(CharacterStatusChange, kind="died"),
    "FavoriteItem": lambda c: FavoriteItem.objects.create(character=c.character, item=c.item),
    "ItemNote": lambda c: ItemNote.objects.create(character=c.character, item=c.item, text="n"),
    "JunkMark": lambda c: JunkMark.objects.create(character=c.character, item=c.item, quantity=1),
    "SelectedCharacter": lambda c: SelectedCharacter.objects.create(
        membership=c.membership, character=c.character
    ),
    "CharacterSpell": lambda c: CharacterSpell.objects.create(
        character=c.character, spell=c.spell, source_key="k", list="known"
    ),
    "CharacterSpellChange": _by_character(CharacterSpellChange, spell_name="Bolt", action="add"),
    "FeatureSpell": lambda c: FeatureSpell.objects.create(feature=c.feature, spell=c.spell),
    "Spell": lambda c: c.spell,
    "SpellSwapOffer": _by_character(
        SpellSwapOffer, source_key="k", source_label="Level 4", class_level=4, pool="known"
    ),
}


@pytest.mark.parametrize("name", sorted(BUILDERS))
def test_slice_b_admin_is_club_scoped(name, login, site_admin, club, other_club):
    build = BUILDERS[name]
    obj = build(_ctx(club, "a"))
    other_obj = build(_ctx(other_club, "b"))
    assert_club_scoped(login(site_admin), obj, club, other_obj)


def test_club_filtered_changelist_does_not_query_per_row(
    login, site_admin, club, django_assert_max_num_queries
):
    for tag in ("a", "b", "c"):
        _by_character(AbilityScoreChange, action="set")(_ctx(club, tag))
    client = login(site_admin)
    with django_assert_max_num_queries(20):
        response = client.get(
            "/admin/character_build/abilityscorechange/", {"character__club__id__exact": club.pk}
        )
    assert response.status_code == 200
