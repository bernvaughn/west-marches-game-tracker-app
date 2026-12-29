import pytest

from downtime.adventure.gates import HIDDEN, LOCKED, OPEN, gate_state
from items.models import ItemTag
from ledger.services import Line, record

pytestmark = [pytest.mark.django_db, pytest.mark.story("D16")]


def make_choice(make_adventure, action, gate=None):
    root = make_adventure(
        action,
        {
            "text": "A choice",
            "choices": [{"label": "Enter", "gate": gate, "goes_to": {"outcome": {}}}],
        },
    )
    return root.choices.get()


def test_ungated_choice_is_open(character, action, make_adventure):
    assert gate_state(character, make_choice(make_adventure, action)) == (OPEN, "")


@pytest.mark.parametrize("quantity", [1, 3])
def test_item_gate_uses_owned_quantity(character, action, item, make_adventure, quantity):
    choice = make_choice(make_adventure, action, {"item_id": item.pk})
    requirement = f"Needs: {item.name}"
    assert gate_state(character, choice) == (LOCKED, requirement)
    record(character, "award", [Line(item=item, quantity=quantity)])
    assert gate_state(character, choice) == (OPEN, requirement)
    assert gate_state(character, choice, holdings={}) == (LOCKED, requirement)


def test_retired_tag_gate_still_matches_owned_items(character, action, item, make_adventure):
    tag = ItemTag.objects.create(club=action.club, name="light", retired=True)
    choice = make_choice(make_adventure, action, {"tag": tag})
    record(character, "award", [Line(item=item, quantity=1)])
    assert gate_state(character, choice) == (LOCKED, "Needs a light item")
    item.tags.add(tag)
    assert gate_state(character, choice) == (OPEN, "Needs a light item")


@pytest.mark.parametrize(("score", "state"), [(None, HIDDEN), (11, HIDDEN), (12, OPEN), (30, OPEN)])
def test_ability_gate_uses_current_score(character, action, make_adventure, score, state):
    character.strength = score
    choice = make_choice(make_adventure, action, {"ability": "strength", "min": 12})
    assert gate_state(character, choice) == (state, "Needs Strength 12 or more")


def test_tag_item_phrase_uses_an_before_a_vowel():
    from downtime.adventure.gates import tag_item_phrase

    assert tag_item_phrase("metal") == "a metal item"
    assert tag_item_phrase("iron") == "an iron item"
    assert tag_item_phrase("Orc") == "an Orc item"
