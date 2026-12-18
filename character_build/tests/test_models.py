"""Tests for character build models."""

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from accounts.models import Membership
from character_build.models import CharacterChoice, CharacterChoiceChange, ProficiencyMark
from character_options.models import (
    CharacterClass,
    Feat,
    FeatureOption,
    OptionFeature,
    Subclass,
)
from ledger.models import AppendOnlyError


@pytest.fixture
def feature(club):
    fighter = CharacterClass.objects.create(club=club, name="Fighter")
    return OptionFeature.objects.create(
        club=club, character_class=fighter, name="Pick", choice_kind="skill", choice_count=2
    )


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_pick_has_at_most_one_value(club, character, feature):
    feat = Feat.objects.create(club=club, name="Alert")
    parts_only = CharacterChoice.objects.create(
        character=character, feature=feature, slot=1, parts={"e1": ["strength"]}
    )
    assert parts_only.value_text() == ""
    with pytest.raises(IntegrityError), transaction.atomic():
        CharacterChoice.objects.create(
            character=character, feature=feature, slot=0, skill="arcana", feat=feat
        )
    pick = CharacterChoice.objects.create(
        character=character, feature=feature, slot=0, skill="sleight_of_hand"
    )
    assert pick.value_text() == "Sleight of Hand"


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_slot_is_unique_per_character_and_feature(character, feature):
    CharacterChoice.objects.create(character=character, feature=feature, slot=0, skill="arcana")
    with pytest.raises(IntegrityError), transaction.atomic():
        CharacterChoice.objects.create(
            character=character, feature=feature, slot=0, skill="history"
        )
    CharacterChoice.objects.create(character=character, feature=feature, slot=1, skill="history")


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_picked_rows_are_protected(club, character, feature):
    feat = Feat.objects.create(club=club, name="Alert")
    option_feature = OptionFeature.objects.create(
        club=club, species=None, character_class=feature.character_class, name="Style"
    )
    option = FeatureOption.objects.create(feature=option_feature, name="Archery")
    subclass = Subclass.objects.create(
        club=club, character_class=feature.character_class, name="Champion"
    )
    pick_feat = CharacterChoice.objects.create(character=character, feature=feature, feat=feat)
    pick_option = CharacterChoice.objects.create(
        character=character, feature=feature, slot=1, option=option
    )
    pick_sub = CharacterChoice.objects.create(
        character=character, feature=feature, slot=2, subclass=subclass
    )
    assert pick_feat.value_text() == "Alert"
    assert pick_option.value_text() == "Archery"
    assert pick_sub.value_text() == "Champion"
    for obj in (feat, option, subclass, feature):
        with pytest.raises(ProtectedError):
            obj.delete()


@pytest.mark.django_db
@pytest.mark.story("U329")
def test_history_is_append_only(character, feature):
    row = CharacterChoiceChange.objects.create(
        character=character, feature=feature, action="made", new_value="Arcana"
    )
    row.note = "edit"
    with pytest.raises(AppendOnlyError):
        row.save()
    with pytest.raises(AppendOnlyError):
        row.delete()
    with pytest.raises(AppendOnlyError):
        CharacterChoiceChange.objects.all().update(note="x")
    with pytest.raises(AppendOnlyError):
        CharacterChoiceChange.objects.all().delete()
    with pytest.raises(ProtectedError):
        feature.delete()


@pytest.mark.django_db
@pytest.mark.story("U324")
def test_proficiency_mark_rules(character):
    member = Membership.objects.get(club=character.club, user=character.owner.user)
    ProficiencyMark.objects.create(character=character, kind="skill", key="arcana", by=member)
    with pytest.raises(IntegrityError), transaction.atomic():
        ProficiencyMark.objects.create(character=character, kind="skill", key="arcana")
    with pytest.raises(IntegrityError), transaction.atomic():
        ProficiencyMark.objects.create(
            character=character, kind="save", key="wisdom", level="expertise"
        )
    ProficiencyMark.objects.create(character=character, kind="save", key="wisdom")
