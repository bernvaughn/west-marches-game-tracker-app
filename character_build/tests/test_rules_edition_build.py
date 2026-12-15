import pytest

from character_build import build
from character_build.models import CharacterChoice
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass
from character_options.services import seed_default_options
from character_options.srd_seed import seed_srd_features
from player_characters.models import Character


@pytest.fixture
def seeded(club):
    seed_default_options(club)
    seed_srd_features(club)
    return club


def _fighter(club, owner, name):
    cls = CharacterClass.objects.for_club(club).get(name="Fighter")
    return Character.objects.create(club=club, owner=owner, name=name, class_option=cls, level=4)


def _rows(state):
    return {(r.name, r.edition) for r in state.features}


@pytest.mark.story("U371")
@pytest.mark.django_db
def test_character_keeps_its_edition_after_club_switch(seeded, character):
    club = seeded
    hero = _fighter(club, character.owner, "Old Hero")
    assert hero.rules_edition == "2024"
    slot = OptionFeature.objects.for_club(club).get(
        character_class=hero.class_option, choice_kind="subclass", edition="2024"
    )
    sub = Subclass.objects.for_club(club).get(
        character_class=hero.class_option, name="Champion", edition="2024"
    )
    feat_feature = (
        OptionFeature.objects.for_club(club)
        .filter(character_class=hero.class_option, choice_kind="feat", edition="2024")
        .first()
    )
    CharacterChoice.objects.create(character=hero, feature=slot, subclass=sub)
    feat = Feat.objects.for_club(club).filter(edition="2024").first()
    if feat_feature:
        CharacterChoice.objects.create(character=hero, feature=feat_feature, feat=feat)

    before = build.load_build(hero)
    club.rules_edition = "2014"
    club.save()
    hero = Character.objects.get(pk=hero.pk)
    after = build.load_build(hero)

    assert _rows(after) == _rows(before)
    assert all(e in ("", "2024") for _, e in _rows(after))
    assert {p.subclass_id for p in after.picks.values() if p.subclass_id} == {sub.pk}
    if feat_feature:
        assert feat.pk in {p.feat_id for p in after.picks.values() if p.feat_id}

    new = _fighter(club, character.owner, "New Hero")
    assert new.rules_edition == "2014"
    state = build.load_build(new)
    assert ("Second Wind", "2014") in _rows(state)
    assert not any(e == "2024" for _, e in _rows(state))
    assert {s.edition for subs in state.subclasses.values() for s in subs} <= {"", "2014"}
