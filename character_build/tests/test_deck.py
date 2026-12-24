"""Tests for the deck of choice cards."""

import pytest
from django.urls import reverse

from character_build import choices
from character_build.build import load_build
from character_build.deck import build_deck
from character_build.views_choices import _ordered
from character_options.effects import normalize
from character_options.models import CharacterClass, Feat, OptionFeature, Subclass


@pytest.fixture
def setup(club, character):
    cls = CharacterClass.objects.create(club=club, name="Fighter")
    Subclass.objects.create(club=club, character_class=cls, name="Battle Master")
    arch = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Archetype",
        level=3,
        choice_kind="subclass",
        choice_count=1,
        description="Pick a path. It shapes your fighting.",
    )
    boost = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Boost",
        level=2,
        choice_kind="feat",
        choice_count=3,
        choice_from=["general"],
        plain_line="Take a feat.",
    )
    Feat.objects.create(club=club, name="Alert", category="general")
    character.class_option = cls
    character.level = 4
    character.save()
    return {"cls": cls, "arch": arch, "boost": boost}


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_one_card_for_a_feature_with_three_slots(character, setup):
    cards = build_deck(character)
    boost = [c for c in cards if c.feature == setup["boost"]]
    assert len(boost) == 1
    assert boost[0].pick_count == 3
    assert boost[0].state == "open"
    assert boost[0].plain_line == "Take a feat."


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_order_follows_the_long_page(character, setup):
    state = load_build(character)
    open_items, _ = choices.split_pending(character, build=state)
    expected = []
    for item in _ordered(state, open_items):
        if item.feature not in expected:
            expected.append(item.feature)
    assert [c.feature for c in build_deck(character, state)] == expected


@pytest.mark.django_db
@pytest.mark.story("U938")
def test_set_aside_card_goes_after_open_cards(character, setup):
    choices.defer_pick(character, setup["boost"], 0, None)
    cards = build_deck(character)
    boost = next(c for c in cards if c.feature == setup["boost"])
    assert boost.state == "open"
    for slot in (1, 2):
        choices.defer_pick(character, setup["boost"], slot, None)
    cards = build_deck(character)
    assert [c.feature for c in cards] == [setup["arch"], setup["boost"]]
    assert [c.state for c in cards] == ["open", "aside"]


@pytest.mark.django_db
@pytest.mark.story("U938")
def test_plain_line_falls_back_to_first_sentence(character, setup):
    arch = next(c for c in build_deck(character) if c.feature == setup["arch"])
    assert arch.plain_line == "Pick a path."


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_long_page_still_renders(club, character, player, login, setup):
    url = reverse("character_build:choices", kwargs={"club_slug": club.slug, "pk": character.pk})
    html = login(player).get(url).content.decode()
    assert html.index("Level 2") < html.index("Level 3")


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_done_card_goes_last(club, character, setup):
    feat = Feat.objects.get(name="Alert")
    Feat.objects.filter(pk=feat.pk).update(repeatable=True)
    for slot in range(3):
        choices.record_pick(character, setup["boost"], slot, feat, "", None)
    cards = build_deck(character)
    states = {c.feature: c.state for c in cards}
    assert states[setup["boost"]] == "done"
    assert states[setup["arch"]] == "open"
    assert [c.state for c in cards] == ["open", "done"]


@pytest.mark.django_db
@pytest.mark.story("U937")
def test_parts_only_feature_makes_a_card(club, character, setup):
    from character_build.tests.test_parts import _choice

    granted = OptionFeature.objects.create(
        club=club,
        character_class=setup["cls"],
        name="Granted",
        level=1,
        effects=normalize(_choice("skill", amount="proficient")),
    )
    cards = [c for c in build_deck(character) if c.feature == granted]
    assert len(cards) == 1
    assert cards[0].state == "open"
    assert cards[0].slots == () and cards[0].pick_count == 0
    assert [p.feature for p in cards[0].pending_parts] == [granted]
