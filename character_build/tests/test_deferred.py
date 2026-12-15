"""Tests for deferred picks and the pending subclass and feat slots."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from character_build import build, choices
from character_build.models import CharacterChoiceChange, DeferredChoice
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass

NOT_AVAILABLE = "Not available yet. Ask your club admin to add it, then choose here."


@pytest.fixture
def setup(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    arch = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
    )
    boost = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Boost",
        level=4,
        choice_kind="feat",
        choice_count=1,
        choice_from=["general"],
    )
    character.class_option = cls
    character.level = 4
    character.save()
    return {"cls": cls, "arch": arch, "boost": boost}


def _page(client, club, character):
    url = reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})
    return client.get(url).content.decode()


@pytest.mark.django_db
@pytest.mark.story("U365")
def test_subclass_slot_pending_then_offered(club, character, player, login, setup):
    assert any(s.feature == setup["arch"] for s in build.pending_choices(character))
    html = _page(login(player), club, character)
    assert NOT_AVAILABLE in html
    Subclass.objects.create(club=club, character_class=setup["cls"], name="Champion")
    html = _page(login(player), club, character)
    assert "Champion" in html and 'type="radio"' in html


@pytest.mark.django_db
@pytest.mark.story("U365")
def test_feat_slot_pending_then_offered(club, character, player, login, setup):
    assert any(s.feature == setup["boost"] for s in build.pending_choices(character))
    assert NOT_AVAILABLE in _page(login(player), club, character)
    Feat.objects.create(club=club, name="Tough", category="general")
    html = _page(login(player), club, character)
    assert "Tough" in html and "<select" in html


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_defer_and_restore(club, character, setup):
    before = (build.active_features(character), build.choice_slots(character))
    choices.defer_pick(character, setup["arch"], 0, None)
    choices.defer_pick(character, setup["arch"], 0, None)
    open_slots, waiting = choices.split_pending(character)
    assert [s.feature for s in waiting] == [setup["arch"]]
    assert setup["arch"] not in [s.feature for s in open_slots]
    assert (build.active_features(character), build.choice_slots(character)) == before
    assert not CharacterChoiceChange.objects.exists()
    choices.restore_pick(character, setup["arch"], 0)
    choices.restore_pick(character, setup["arch"], 0)
    open_slots, waiting = choices.split_pending(character)
    assert not waiting and setup["arch"] in [s.feature for s in open_slots]


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_defer_rejects_made_or_foreign_slot(club, character, setup):
    with pytest.raises(ValidationError):
        choices.defer_pick(character, setup["arch"], 5, None)
    sub = Subclass.objects.create(club=club, character_class=setup["cls"], name="Champion")
    choices.record_pick(character, setup["arch"], 0, sub, "", None)
    with pytest.raises(ValidationError):
        choices.defer_pick(character, setup["arch"], 0, None)


@pytest.mark.django_db
@pytest.mark.story("U364")
def test_record_pick_clears_deferral(club, character, setup):
    sub = Subclass.objects.create(club=club, character_class=setup["cls"], name="Champion")
    choices.defer_pick(character, setup["arch"], 0, None)
    choices.record_pick(character, setup["arch"], 0, sub, "", None)
    assert not DeferredChoice.objects.exists()
