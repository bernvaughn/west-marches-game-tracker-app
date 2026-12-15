"""Tests for picks, history and who may pick."""

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Membership
from character_build import choices
from character_build.models import CharacterChoice, CharacterChoiceChange
from character_options.models import CharacterClass, Feat, FeatureOption, OptionFeature, Subclass


@pytest.fixture
def setup(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    character.class_option = cls
    character.level = 5
    character.save()
    skills = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skills",
        choice_kind="skill",
        choice_count=2,
        choice_from=["athletics", "history", "arcana"],
    )
    OptionFeature.objects.create(
        club=club, character_class=cls, name="Gift", grants_skills=["arcana"]
    )
    return cls, skills


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_allowed_skills_exclude_grants_and_picks(character, setup):
    _cls, skills = setup
    keys = [a.key for a in choices.allowed_values(character, skills)]
    assert keys == ["athletics", "history"]
    choices.record_pick(character, skills, 0, "history", "", None)
    assert [a.key for a in choices.allowed_values(character, skills, slot=1)] == ["athletics"]
    assert "history" in [a.key for a in choices.allowed_values(character, skills, slot=0)]


@pytest.mark.django_db
@pytest.mark.story("U327")
def test_validation_errors_write_nothing(character, setup):
    _cls, skills = setup
    with pytest.raises(ValidationError, match="Arcana is already a proficiency"):
        choices.record_pick(character, skills, 0, "arcana", "", None)
    with pytest.raises(ValidationError):
        choices.record_pick(character, skills, 2, "history", "", None)
    with pytest.raises(ValidationError):
        choices.record_pick(character, skills, 0, "stealth", "", None)
    skills.is_active = False
    skills.save()
    with pytest.raises(ValidationError):
        choices.record_pick(character, skills, 0, "history", "", None)
    assert not CharacterChoice.objects.exists()
    assert not CharacterChoiceChange.objects.exists()


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_record_and_clear_write_history(club, character, player, setup):
    _cls, skills = setup
    by = Membership.objects.get(user=player, club=club)
    choices.record_pick(character, skills, 0, "history", "note", by)
    choices.record_pick(character, skills, 0, "history", "note", by)
    assert CharacterChoiceChange.objects.count() == 1
    choices.record_pick(character, skills, 0, "athletics", "", by)
    change = CharacterChoiceChange.objects.first()
    assert (change.action, change.old_value, change.new_value) == (
        "changed",
        "History",
        "Athletics",
    )
    choices.clear_pick(character, skills, 0, by)
    assert CharacterChoiceChange.objects.first().action == "cleared"
    assert CharacterChoiceChange.objects.first().old_value == "Athletics"
    with pytest.raises(ValidationError):
        choices.clear_pick(character, skills, 0, by)
    assert [c.action for c in CharacterChoiceChange.objects.order_by("id")] == [
        "made",
        "changed",
        "cleared",
    ]


@pytest.mark.django_db
@pytest.mark.story("U329")
def test_subclass_and_option_values(club, character, setup):
    cls, _skills = setup
    arch = OptionFeature.objects.create(
        club=club, character_class=cls, name="Arch", choice_kind="subclass", choice_count=1
    )
    sub = Subclass.objects.create(club=club, character_class=cls, name="Champion")
    Subclass.objects.create(club=club, character_class=cls, name="Old", is_active=False)
    assert [a.value for a in choices.allowed_values(character, arch)] == [sub]
    pick = choices.record_pick(character, arch, 0, sub, "", None)
    assert pick.subclass == sub
    style = OptionFeature.objects.create(
        club=club, character_class=cls, name="Style", choice_kind="option", choice_count=1
    )
    opt = FeatureOption.objects.create(feature=style, name="Archery")
    assert choices.record_pick(character, style, 0, opt, "", None).option == opt


@pytest.mark.django_db
@pytest.mark.story("U326")
def test_feat_values_respect_repeatable(club, character, setup):
    cls, _skills = setup
    feat_slot = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="ASI",
        choice_kind="feat",
        choice_count=2,
        choice_from=["general"],
    )
    alert = Feat.objects.create(club=club, name="Alert", category="general")
    Feat.objects.create(club=club, name="Tough", category="origin")
    choices.record_pick(character, feat_slot, 0, alert, "", None)
    assert [a.value for a in choices.allowed_values(character, feat_slot, slot=1)] == []
    alert.repeatable = True
    alert.save()
    assert len(choices.allowed_values(character, feat_slot, slot=1)) == 1


@pytest.mark.django_db
@pytest.mark.story("U330")
def test_permissions(club, character, player, other_player, game_master, club_admin, site_admin):
    from django.contrib.auth.models import AnonymousUser

    assert choices.can_make_pick(player, character)
    assert not choices.can_correct_pick(player, character)
    for staff in (game_master, club_admin, site_admin):
        assert choices.can_make_pick(staff, character)
        assert choices.can_correct_pick(staff, character)
    assert not choices.can_make_pick(other_player, character)
    assert not choices.can_correct_pick(other_player, character)
    assert not choices.can_make_pick(AnonymousUser(), character)
    assert not choices.can_correct_pick(AnonymousUser(), character)
    character.archived_at = timezone.now()
    assert not choices.can_make_pick(player, character)
    assert choices.can_make_pick(game_master, character)
