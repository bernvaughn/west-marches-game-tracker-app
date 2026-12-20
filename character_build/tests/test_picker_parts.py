# ruff: noqa: F811
"""Tests for choosing the parts of a pick on the choices page."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_build import choices
from character_build.models import CharacterChoice, CharacterChoiceChange
from character_build.tests import effect_factories as factories
from character_build.tests.test_numbers import grant, hero, pick  # noqa: F401

PARTS = "U630"


def _url(club, character):
    return reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})


def _post(client, club, hero, feature, slot, data):
    prefix = f"pick-{feature.pk}-{slot}"
    body = {f"{prefix}-{k}": v for k, v in data.items()}
    body["action"] = "save"
    return client.post(_url(club, hero), body)


def _asi_post(client, club, hero, asi, first, second):
    return _post(
        client,
        club,
        hero,
        hero.slot_feature,
        0,
        {"value": str(asi.pk), "part-e1-0": first, "part-e1-1": second},
    )


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_asi_gives_two_to_one_score_in_one_post(club, hero, player, login):
    asi = factories.asi_feat(club)
    resp = _asi_post(login(player), club, hero, asi, "strength", "strength")
    assert resp.status_code == 302
    saved = CharacterChoice.objects.get()
    assert saved.parts == {"e1": ["strength", "strength"]}
    assert saved.pre_automation is False
    change = CharacterChoiceChange.objects.get()
    assert change.new_value == "Ability Score Improvement: Strength +2"


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_asi_gives_one_to_each_of_two_scores(club, hero, player, login):
    asi = factories.asi_feat(club)
    _asi_post(login(player), club, hero, asi, "strength", "dexterity")
    text = choices.pick_text(hero.slot_feature, CharacterChoice.objects.get())
    assert text == "Ability Score Improvement: Strength +1, Dexterity +1"


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_a_part_past_the_cap_is_refused(club, hero, player, login):
    hero.strength = 19
    hero.save()
    asi = factories.asi_feat(club)
    resp = _asi_post(login(player), club, hero, asi, "strength", "strength")
    assert resp.status_code == 400
    assert "Strength would pass 20" in resp.content.decode()
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_missing_parts_are_refused_and_the_card_shows_part_inputs(club, hero, player, login):
    asi = factories.asi_feat(club)
    resp = _asi_post(login(player), club, hero, asi, "strength", "")
    body = resp.content.decode()
    assert resp.status_code == 400
    assert "Part 2 of 2" in body
    assert not CharacterChoice.objects.exists()


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_a_pick_with_missing_parts_shows_an_open_card(club, hero, player, login):
    pick(hero, factories.asi_feat(club))
    body = login(player).get(_url(club, hero)).content.decode()
    assert "Part 1 of 2" in body
    assert ">Confirm</button>" in body
    assert "Your pick:" in body


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_parts_save_on_a_pick_with_missing_parts(club, hero, player, login):
    pick(hero, factories.asi_feat(club))
    feature = hero.slot_feature
    resp = _post(
        login(player), club, hero, feature, 0, {"part-e1-0": "strength", "part-e1-1": "dexterity"}
    )
    assert resp.status_code == 302
    saved = CharacterChoice.objects.get()
    assert saved.parts == {"e1": ["strength", "dexterity"]}
    assert saved.pre_automation is False


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_a_granted_choice_feature_shows_an_open_card_and_saves(club, hero, player, login):
    skilled = grant(
        club,
        hero,
        [{"target": "skill", "key": "choice", "choose": {"count": 2}, "amount": "proficient"}],
        name="Skilled",
    )
    client = login(player)
    body = client.get(_url(club, hero)).content.decode()
    assert "Skilled" in body and "Part 2 of 2" in body
    resp = _post(client, club, hero, skilled, 0, {"part-e1-0": "athletics", "part-e1-1": "history"})
    assert resp.status_code == 302
    saved = CharacterChoice.objects.get(feature=skilled)
    assert saved.parts == {"e1": ["athletics", "history"]}
    assert CharacterChoiceChange.objects.get().new_value == "Athletics, History"
    assert "Part 1 of 2" not in client.get(_url(club, hero)).content.decode()


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_changing_an_old_pick_clears_pre_automation(club, hero):
    tough = factories.tough(club)
    old = pick(hero, tough, pre=True)
    other = factories.observant(club)
    membership = Membership.objects.get(pk=hero.owner_id)
    choices.record_pick(hero, hero.slot_feature, 0, other, "", membership)
    old.refresh_from_db()
    assert old.pre_automation is False and old.feat == other


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_a_gm_correction_keeps_old_parts_when_the_value_is_unchanged(club, hero):
    asi = factories.asi_feat(club)
    pick(hero, asi, parts={"e1": ["strength", "dexterity"]})
    choices.record_pick(hero, hero.slot_feature, 0, asi, "a note", None)
    assert CharacterChoice.objects.get().parts == {"e1": ["strength", "dexterity"]}


@pytest.mark.django_db
@pytest.mark.story(PARTS)
def test_parts_for_a_value_without_choice_effects_are_refused(club, hero):
    from django.core.exceptions import ValidationError

    tough = factories.tough(club)
    with pytest.raises(ValidationError):
        choices.record_pick(hero, hero.slot_feature, 0, tough, "", None, parts={"e1": ["strength"]})
