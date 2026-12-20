import pytest

from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_options.models import FeatureOption
from play_tracker.state import clean, full_state
from play_tracker.tracker import SNAPSHOT_VERSION, Tracker, snapshot, tracker_for

pytestmark = [pytest.mark.django_db, pytest.mark.story("U842")]


def _ac(value, **kw):
    return {"id": "e1", "target": "ac", "amount": "fixed", "value": value} | kw


def _snap(hero):  # noqa: F811
    return snapshot(tracker_for(hero))


def test_tortle_like_state_lists_deltas(club, hero):  # noqa: F811
    adv = {"id": "e2", "target": "save", "key": "strength", "amount": "advantage", "value": 0}
    feature = grant(
        club,
        hero,
        [_ac(4, condition="while_on"), adv | {"condition": "while_on"}],
        state_name="Withdrawn",
        uses_kind="fixed",
        uses_count=1,
        recharge="short",
    )
    snap = _snap(hero)
    assert snap["version"] == SNAPSHOT_VERSION
    (state,) = snap["states"]
    assert state["key"] == f"state-{feature.pk}"
    assert (state["label"], state["feature"]) == ("Withdrawn", f"feature-{feature.pk}")
    assert state["box"] == state["feature"]
    assert {"target": "ac", "key": "", "amount": 4} in state["deltas"]
    assert {"target": "save", "key": "strength", "advantage": True} in state["deltas"]


def test_state_without_uses_has_no_box(club, hero):  # noqa: F811
    grant(club, hero, [_ac(1, condition="while_on")], state_name="Shifted")
    (state,) = _snap(hero)["states"]
    assert state["box"] == ""


def test_use_pick_options_work_against_the_state_on(club, hero):  # noqa: F811
    feature = grant(
        club,
        hero,
        [_ac(1, condition="while_on")],
        state_name="Revealed",
        choice_kind="option",
        choice_count=1,
        choice_timing="use",
    )
    FeatureOption.objects.create(
        feature=feature, name="Wings", effects=[_ac(2, condition="while_on")]
    )
    FeatureOption.objects.create(feature=feature, name="Plain")
    (pick,) = _snap(hero)["picks"]
    assert (pick["feature"], pick["timing"]) == (f"feature-{feature.pk}", "use")
    options = {o["label"]: o for o in pick["options"]}
    assert options["Wings"]["deltas"] == [{"target": "ac", "key": "", "amount": 2}]
    assert options["Plain"]["deltas"] == []


def test_long_rest_skill_pick(club, hero):  # noqa: F811
    feature = grant(club, hero, [], choice_kind="skill", choice_count=1, choice_timing="long_rest")
    (pick,) = _snap(hero)["picks"]
    assert pick["timing"] == "long_rest" and pick["feature"] == f"feature-{feature.pk}"
    stealth = next(o for o in pick["options"] if o["key"] == "stealth")
    assert any(d["key"] == "stealth" and d["amount"] > 0 for d in stealth["deltas"])


def test_build_timed_feature_is_not_a_pick(club, hero):  # noqa: F811
    grant(club, hero, [], choice_kind="skill", choice_count=1)
    assert _snap(hero)["picks"] == []


def test_version_one_snapshot_loads(club, hero):  # noqa: F811
    old = _snap(hero)
    old.pop("states")
    old.pop("picks")
    old["version"] = 1
    tracker = Tracker.from_snapshot(old)
    assert tracker.states == () and tracker.picks == ()
    state = clean({"hp": 3, "on": ["state-9"], "picked": {"feature-9": "x"}}, old)
    assert state["on"] == [] and state["picked"] == {}


def test_clean_keeps_known_states_and_picks():
    snap = {
        "states": [{"key": "state-1"}],
        "picks": [{"feature": "feature-1", "options": [{"key": "a"}]}],
        "boxes": [],
    }
    state = clean(
        {"on": ["state-1", "state-1", "state-2"], "picked": {"feature-1": "a", "feature-2": "a"}},
        snap,
    )
    assert state["on"] == ["state-1"] and state["picked"] == {"feature-1": "a"}
    assert full_state(snap)["on"] == [] and full_state(snap)["picked"] == {}
