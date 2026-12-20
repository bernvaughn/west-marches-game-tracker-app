import pytest

from play_tracker import actions
from play_tracker.state import full_state

pytestmark = pytest.mark.story("U842")

SNAP = {
    "max_hp": 10,
    "boxes": [{"key": "feature-1", "count": 1}],
    "states": [
        {"key": "state-1", "feature": "feature-1", "box": "feature-1", "deltas": []},
        {"key": "state-2", "feature": "feature-2", "box": "", "deltas": []},
    ],
    "picks": [
        {
            "feature": "feature-2",
            "timing": "use",
            "options": [{"key": "a", "deltas": []}, {"key": "b", "deltas": []}],
        }
    ],
}


def test_turn_on_spends_a_use_and_does_not_change_the_input():
    state = full_state(SNAP)
    new = actions.turn_on(state, SNAP, "state-1")
    assert new["on"] == ["state-1"] and new["spent"] == {"feature-1": 1}
    assert state == full_state(SNAP)


def test_turn_on_with_no_uses_left():
    state = actions.turn_on(full_state(SNAP), SNAP, "state-1")
    state["on"] = []
    with pytest.raises(ValueError, match="No uses left"):
        actions.turn_on(state, SNAP, "state-1")


def test_turn_on_already_on_is_a_copy():
    state = actions.turn_on(full_state(SNAP), SNAP, "state-1")
    again = actions.turn_on(state, SNAP, "state-1")
    assert again == state and again is not state


def test_unknown_key():
    with pytest.raises(ValueError):
        actions.turn_on(full_state(SNAP), SNAP, "state-9")


def test_use_pick_is_required_and_stored():
    with pytest.raises(ValueError):
        actions.turn_on(full_state(SNAP), SNAP, "state-2")
    with pytest.raises(ValueError):
        actions.turn_on(full_state(SNAP), SNAP, "state-2", pick="z")
    new = actions.turn_on(full_state(SNAP), SNAP, "state-2", pick="a")
    assert new["on"] == ["state-2"] and new["picked"] == {"feature-2": "a"}


def test_turn_off_is_free_and_drops_the_pick():
    on = actions.turn_on(full_state(SNAP), SNAP, "state-2", pick="b")
    off = actions.turn_off(on, SNAP, "state-2")
    assert off["on"] == [] and off["picked"] == {}
    spent = actions.turn_on(full_state(SNAP), SNAP, "state-1")
    assert actions.turn_off(spent, SNAP, "state-1")["spent"] == {"feature-1": 1}


def test_turn_off_when_off_is_a_copy():
    state = full_state(SNAP)
    assert actions.turn_off(state, SNAP, "state-1") == state
