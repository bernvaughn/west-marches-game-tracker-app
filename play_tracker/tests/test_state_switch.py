import re

import pytest
from django.urls import reverse
from django.utils import timezone

from character_build.tests.test_numbers import grant, hero  # noqa: F401
from character_options.models import FeatureOption
from play_tracker import live, rests
from play_tracker.models import PlayCopyChange
from play_tracker.tests import factories

pytestmark = [pytest.mark.django_db, pytest.mark.story("U851")]


def _ac(value, **kw):
    return {"id": "e1", "target": "ac", "amount": "fixed", "value": value} | kw


ADV = {
    "id": "e2",
    "target": "save",
    "key": "strength",
    "amount": "advantage",
    "value": 0,
    "condition": "while_on",
}


@pytest.fixture
def shell(club, hero):  # noqa: F811
    feature = grant(
        club,
        hero,
        [_ac(4, condition="while_on"), ADV],
        name="Shell Defense",
        state_name="Withdrawn",
        uses_kind="fixed",
        uses_count=1,
        recharge="short",
    )
    return feature, factories.make_play_copy(hero)


def _act(login, player, club, copy, **data):
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    return login(player).post(url, data)


def _page(login, player, club, copy):
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    return login(player).get(url).content.decode()


def _ac_cell(html):
    match = re.search(r"<dt>AC\s*(?:<span.*?</span></span>)?\s*</dt><dd>(\d+)</dd>", html)
    assert match is not None
    return match.group(1)


def test_shell_defense_on_and_off(club, shell, login, player):
    feature, copy = shell
    key = f"state-{feature.pk}"
    base = int(_ac_cell(_page(login, player, club, copy)))
    response = _act(login, player, club, copy, op="state_on", state=key)
    assert response.status_code == 302
    html = _page(login, player, club, copy)
    assert int(_ac_cell(html)) == base + 4
    assert ">advantage<" in html
    copy.refresh_from_db()
    assert copy.state["on"] == [key] and copy.state["spent"] == {f"feature-{feature.pk}": 1}
    _act(login, player, club, copy, op="state_off", state=key)
    html = _page(login, player, club, copy)
    assert int(_ac_cell(html)) == base and ">advantage<" not in html


def test_no_uses_left_is_refused_and_disabled(club, shell, login, player):
    feature, copy = shell
    key = f"state-{feature.pk}"
    _act(login, player, club, copy, op="state_on", state=key)
    _act(login, player, club, copy, op="state_off", state=key)
    json = {"HTTP_ACCEPT": "application/json"}
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    assert login(player).post(url, {"op": "state_on", "state": key}, **json).status_code == 400
    html = _page(login, player, club, copy)
    assert re.search(r'role="switch"[^>]*disabled>No uses left<', html)


def test_unknown_state(club, shell, login, player):
    _, copy = shell
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    response = login(player).post(
        url, {"op": "state_on", "state": "state-0"}, HTTP_ACCEPT="application/json"
    )
    assert response.status_code == 400


def test_long_rest_clears_states(shell):
    feature, copy = shell
    state = dict(copy.state, on=[f"state-{feature.pk}"])
    assert rests.long_rest(state, copy.snapshot)["on"] == []
    assert rests.short_rest(state, copy.snapshot)["on"] == state["on"]


def test_undo_turns_it_back(club, shell, login, player):
    feature, copy = shell
    _act(login, player, club, copy, op="state_on", state=f"state-{feature.pk}")
    login(player).post(reverse("play_tracker:undo", args=[club.slug, copy.pk]))
    copy.refresh_from_db()
    assert copy.state["on"] == [] and copy.state["spent"] == {}
    assert PlayCopyChange.objects.filter(play_copy=copy).exists()


def test_read_only_copy_refuses(club, shell, hero, login, player):  # noqa: F811
    feature, copy = shell
    hero.died_on = timezone.localdate()
    hero.save()
    response = _act(login, player, club, copy, op="state_on", state=f"state-{feature.pk}")
    assert response.status_code == 409


def test_state_with_options(club, hero, login, player):  # noqa: F811
    feature = grant(
        club,
        hero,
        [_ac(1, condition="while_on")],
        name="Revelation",
        state_name="Revealed",
        choice_kind="option",
        choice_count=1,
        choice_timing="use",
    )
    FeatureOption.objects.create(
        feature=feature, name="Wings", effects=[_ac(2, condition="while_on")]
    )
    FeatureOption.objects.create(feature=feature, name="Plain")
    copy = factories.make_play_copy(hero)
    key = f"state-{feature.pk}"
    base = int(_ac_cell(_page(login, player, club, copy)))
    assert 'name="pick"' in _page(login, player, club, copy)
    json = {"HTTP_ACCEPT": "application/json"}
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    assert login(player).post(url, {"op": "state_on", "state": key}, **json).status_code == 400
    wings = next(
        o["key"] for p in copy.snapshot["picks"] for o in p["options"] if o["label"] == "Wings"
    )
    _act(login, player, club, copy, op="state_on", state=key, pick=wings)
    assert int(_ac_cell(_page(login, player, club, copy))) == base + 3


def test_live_deltas_and_shown_reference():
    snap = {
        "states": [
            {
                "key": "s1",
                "feature": "f1",
                "box": "",
                "deltas": [{"target": "ac", "key": "", "amount": 2}],
            },
            {
                "key": "s2",
                "feature": "f2",
                "box": "",
                "deltas": [
                    {"target": "initiative", "key": "", "amount": 1},
                    {"target": "save", "key": "strength", "advantage": True},
                ],
            },
        ],
        "picks": [
            {
                "feature": "f1",
                "timing": "use",
                "options": [
                    {
                        "key": "a",
                        "label": "A",
                        "deltas": [{"target": "ability", "key": "strength", "amount": 2}],
                    }
                ],
            },
        ],
    }
    state = {"on": ["s1", "s2"], "picked": {"f1": "a"}}
    deltas = live.live_deltas(snap, state)
    assert len(deltas) == 4
    assert live.live_deltas(snap, {"on": [], "picked": {"f1": "a"}}) == []
    ref = {
        "ac": 10,
        "initiative": "−1",
        "passive_perception": None,
        "abilities": [{"key": "strength", "label": "Strength", "score": 10, "modifier": "+0"}],
        "saves": [{"label": "Strength", "modifier": "+2", "proficient": False}],
        "skills": [],
    }
    shown = live.shown_reference(ref, deltas)
    assert shown["ac"] == 12 and shown["initiative"] == "+0"
    assert shown["abilities"][0]["score"] == 12 and shown["abilities"][0]["modifier"] == "+1"
    assert shown["saves"][0]["advantage"] is True
    assert ref["ac"] == 10 and "advantage" not in ref["saves"][0]
