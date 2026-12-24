# ruff: noqa: F811
"""Tests for clearer choice cards: the kind in the count, labelled ability rows, change preview."""

import pytest
from django.urls import reverse

from character_build import choices
from character_build.models import CharacterChoice
from character_build.tests import effect_factories as factories
from character_build.tests.test_deck_hand import _field, _pick_url, one_pick, skills  # noqa: F401
from character_build.tests.test_numbers import hero, pick  # noqa: F401

pytestmark = pytest.mark.django_db


def _deck_url(club, character):
    return reverse(
        "character_build:choices_deck", kwargs={"club_slug": club.slug, "pk": character.pk}
    )


@pytest.mark.story("U1109")
def test_deck_card_and_hand_legend_say_the_kind(club, character, player, login, skills):
    client = login(player)
    assert "Pick 3 skills" in client.get(_deck_url(club, character), follow=True).content.decode()
    html = client.get(_pick_url(club, character, skills)).content.decode()
    assert "Skills: Pick 3 skills" in html


@pytest.mark.story("U1109")
def test_count_text_uses_the_singular_for_one(club, character, player, login, one_pick):
    html = login(player).get(_pick_url(club, character, one_pick)).content.decode()
    assert "Training: Pick 1 skill<" in html


@pytest.mark.story("U1110")
def test_ability_rows_are_labelled_with_a_hint(club, hero, player, login):
    pick(hero, factories.asi_feat(club))
    html = login(player).get(_pick_url(club, hero, hero.slot_feature)).content.decode()
    assert "First +1" in html and "Second +1" in html
    assert "Pick one ability twice for +2." in html
    assert "Part 1 of 2" not in html


@pytest.mark.story("U1111")
def test_result_shows_while_picking_and_after_save(club, hero, player, login):
    asi = factories.asi_feat(club)
    pick(hero, asi)
    feature = hero.slot_feature
    url = _pick_url(club, hero, feature)
    prefix = f"pick-{feature.pk}-0"
    client = login(player)
    resp = client.post(
        url,
        {
            "preview": f"{feature.pk}-0",
            f"{prefix}-part-e1-0": "strength",
            f"{prefix}-part-e1-1": "strength",
        },
    )
    assert "Result: Strength +2" in resp.content.decode()
    choice = CharacterChoice.objects.get()
    choice.parts = {"e1": ["strength", "wisdom"]}
    choice.save()
    assert choices.pick_text(feature, choice).endswith("Strength +1, Wisdom +1")


@pytest.mark.story("U1112")
def test_pick_page_has_one_visible_save_button(club, hero, player, login):
    pick(hero, factories.asi_feat(club))
    html = login(player).get(_pick_url(club, hero, hero.slot_feature)).content.decode()
    assert html.count(">Save</button>") == 2  # one hidden for Enter, one in the save bar
    assert html.count("visually-hidden") >= 1
    assert ">Confirm</button>" not in html


@pytest.mark.story("U1113")
def test_change_mode_preview_shows_and_saves_nothing(club, character, player, login, skills):
    for slot, key in enumerate(["athletics", "arcana", "stealth"]):
        choices.record_pick(character, skills, slot, key, "", character.owner)
    url = _pick_url(club, character, skills)
    client = login(player)
    body = {
        "change": "1",
        "preview": f"{skills.pk}-0",
        _field(skills): ["athletics", "history", "stealth"],
    }
    assert client.post(url, body).status_code == 200
    assert {c.skill for c in CharacterChoice.objects.all()} == {"athletics", "arcana", "stealth"}
    body["preview"] = "999-0"
    assert client.post(url, body).status_code == 404
