"""A feature's Gain temp HP button on the play copy."""

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import Membership
from play_tracker import actions
from play_tracker.models import PlayCopyChange
from play_tracker.tests import factories
from play_tracker.tracker import Box, Tracker, tracker_for

pytestmark = pytest.mark.django_db

JSON = {"HTTP_ACCEPT": "application/json"}
STORY = "U851"


@pytest.fixture
def setup(club, player):
    char = factories.wizard(club, Membership.objects.get(user=player, club=club))
    feat = factories.feature_with_uses(char, "long", count=2, name="Shifting")
    feat.effects = [{"id": "t1", "target": "temp_hp", "amount": "proficiency_times", "value": 2}]
    feat.save()
    return char, feat, factories.make_play_copy(char)


def _act(login, user, club, copy, **data):
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    return login(user).post(url, data, **JSON)


@pytest.mark.story(STORY)
def test_box_carries_the_number(setup):
    char, feat, copy = setup
    boxes = {b.key: b for b in tracker_for(char).boxes}
    assert boxes[f"feature-{feat.pk}"].temp_hp == 6


@pytest.mark.story(STORY)
def test_button_renders(club, setup, login, player):
    _char, _feat, copy = setup
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    assert "Gain 6 temp HP" in login(player).get(url).content.decode()


@pytest.mark.story(STORY)
def test_read_only_copy_has_no_button(club, setup, login, player):
    char, _feat, copy = setup
    char.died_on = timezone.localdate()
    char.save()
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    assert "Gain 6 temp HP" not in login(player).get(url).content.decode()


@pytest.mark.story(STORY)
def test_gain_keeps_the_higher_and_undo(club, setup, login, player):
    _char, feat, copy = setup
    key = f"feature-{feat.pk}"
    data = _act(login, player, club, copy, op="gain_temp", box=key).json()
    assert data["state"]["temp_hp"] == 6
    change = PlayCopyChange.objects.get(play_copy=copy)
    assert change.summary == "Gain 6 temp HP from Shifting"
    _act(login, player, club, copy, op="gain_temp", box=key)
    copy.refresh_from_db()
    assert copy.state["temp_hp"] == 6
    copy.state = {**copy.state, "temp_hp": 9}
    copy.save()
    _act(login, player, club, copy, op="gain_temp", box=key)
    copy.refresh_from_db()
    assert copy.state["temp_hp"] == 9
    assert PlayCopyChange.objects.filter(play_copy=copy).count() == 1
    undo = reverse("play_tracker:undo", args=[club.slug, copy.pk])
    login(player).post(undo, **JSON)
    copy.refresh_from_db()
    assert copy.state["temp_hp"] == 0


@pytest.mark.story(STORY)
def test_box_without_temp_hp_is_refused(club, setup, login, player):
    _char, _feat, copy = setup
    assert _act(login, player, club, copy, op="gain_temp", box="slot-1").status_code == 400
    assert _act(login, player, club, copy, op="gain_temp", box="zz").status_code == 400


@pytest.mark.story(STORY)
def test_pure_action_does_not_stack():
    state = {"hp": 5, "temp_hp": 4, "death": {"success": 0, "fail": 0}, "spent": {}}
    assert actions.gain_temp(state, 6)["temp_hp"] == 6
    assert actions.gain_temp(state, 2)["temp_hp"] == 4


@pytest.mark.story(STORY)
def test_old_snapshot_without_temp_hp_loads(setup):
    _char, _feat, copy = setup
    snap = {
        **copy.snapshot,
        "boxes": [{k: v for k, v in b.items() if k != "temp_hp"} for b in copy.snapshot["boxes"]],
    }
    assert all(b.temp_hp == 0 for b in Tracker.from_snapshot(snap).boxes)
    assert Box.__dataclass_fields__["temp_hp"].default == 0
