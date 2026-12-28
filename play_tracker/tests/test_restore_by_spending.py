"""Restore a feature use by spending a slot on the play copy."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from character_options.models import OptionFeature
from play_tracker import actions
from play_tracker.models import PlayCopyChange
from play_tracker.tests import factories
from play_tracker.tracker import Box, Tracker

pytestmark = [pytest.mark.django_db, pytest.mark.story("U794")]

JSON = {"HTTP_ACCEPT": "application/json"}


def _payers(boxes, use, state):
    return [b for b in actions.candidates(boxes, use) if actions.can_pay(use, b, state)]


def _use(cost):
    return Box(
        "feature-1", "feature_use", "Illusory Self", 1, "long", "features", restore_with=cost
    )


def _slot(n, count=2):
    return Box(f"slot-{n}", "spell_slot", f"{n}th level", count, "long", "spell_slots", level=n)


def _pact(level=3):
    return Box("pact", "pact_slot", "Pact", 1, "short", "pact", level=level)


def test_trade_spends_cost_and_gives_back_a_use():
    state = {"spent": {"feature-1": 1}}
    new = actions.trade(state, "feature-1", "slot-3", 1)
    assert new["spent"] == {"slot-3": 1}
    assert state == {"spent": {"feature-1": 1}}


def test_payers_keep_slots_at_level_with_one_left():
    use = _use({"kind": "spell_slot", "min_level": 3})
    boxes = [_slot(2), _slot(3), _slot(4), _pact(3), _pact(2)]
    state = {"spent": {"slot-4": 2}}
    assert [b.key for b in _payers(boxes[:4], use, state)] == ["slot-3", "pact"]
    assert _payers([_slot(2), _pact(2)], use, state) == []


def test_pact_cost_takes_only_the_pact_box():
    use = _use({"kind": "pact_slot"})
    assert [b.key for b in _payers([_slot(5), _pact(1)], use, {"spent": {}})] == ["pact"]


@pytest.fixture
def setup(club, player):
    wiz = factories.wizard(club, Membership.objects.get(user=player, club=club))
    feature = OptionFeature.objects.create(
        club=club,
        character_class=wiz.class_option,
        name="Illusory Self",
        level=1,
        edition=wiz.rules_edition,
        uses_kind="fixed",
        uses_count=1,
        recharge="long",
        restore_with={"kind": "spell_slot", "min_level": 2},
    )
    copy = factories.make_play_copy(wiz)
    return copy, f"feature-{feature.pk}"


def _post(login, user, club, copy, **data):
    url = reverse("play_tracker:act", args=[club.slug, copy.pk])
    return login(user).post(url, data, **JSON)


def _spend_use(login, player, club, copy, key):
    return _post(login, player, club, copy, op="spend", box=key)


def test_trade_writes_one_restore_change_and_undo_puts_both_back(login, player, club, setup):
    copy, key = setup
    _spend_use(login, player, club, copy, key)
    response = _post(login, player, club, copy, op="trade", box=key, cost="slot-2")
    assert response.status_code == 200
    left = response.json()["left"]
    assert left[key] == 1
    before = Tracker.from_snapshot(copy.snapshot)
    assert left["slot-2"] == next(b.count for b in before.boxes if b.key == "slot-2") - 1
    row = PlayCopyChange.objects.filter(play_copy=copy).latest("id")
    assert row.kind == "restore"
    assert row.summary == "Illusory Self: restored, spent a 2nd-level slot"
    undo = login(player).post(reverse("play_tracker:undo", args=[club.slug, copy.pk]), **JSON)
    assert undo.json()["left"][key] == 0
    assert undo.json()["left"]["slot-2"] == left["slot-2"] + 1


@pytest.mark.parametrize(
    "spent_use, cost",
    [(False, "slot-2"), (True, "slot-1"), (True, "nope"), (True, "pact")],
)
def test_trade_refuses_what_cannot_pay(login, player, club, setup, spent_use, cost):
    copy, key = setup
    if spent_use:
        _spend_use(login, player, club, copy, key)
    response = _post(login, player, club, copy, op="trade", box=key, cost=cost)
    assert response.status_code == 400


def test_trade_refuses_an_empty_slot(login, player, club, setup):
    copy, key = setup
    _spend_use(login, player, club, copy, key)
    count = next(b.count for b in Tracker.from_snapshot(copy.snapshot).boxes if b.key == "slot-2")
    for _ in range(count):
        _post(login, player, club, copy, op="spend", box="slot-2")
    response = _post(login, player, club, copy, op="trade", box=key, cost="slot-2")
    assert response.status_code == 400


def test_trade_refuses_a_use_without_a_cost(login, player, club, setup):
    copy, _ = setup
    response = _post(login, player, club, copy, op="trade", box="slot-2", cost="slot-3")
    assert response.status_code == 400


def test_page_shows_control_only_for_slots_that_can_pay(login, player, club, setup):
    copy, key = setup
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    html = login(player).get(url).content.decode()
    assert "Restore by spending" in html
    assert "data-pc-trade hidden" in html
    _spend_use(login, player, club, copy, key)
    html = login(player).get(url).content.decode()
    assert "data-pc-trade hidden" not in html
    assert 'value="slot-1"' not in html.split("data-pc-trade")[1].split("</select>")[0]


def test_old_snapshot_without_new_fields_still_works(login, player, club, setup):
    copy, key = setup
    for b in copy.snapshot["boxes"]:
        b.pop("level", None)
        b.pop("restore_with", None)
    copy.save()
    tracker = Tracker.from_snapshot(copy.snapshot)
    assert all(b.level == 0 and b.restore_with == {} for b in tracker.boxes)
    assert _post(login, player, club, copy, op="spend", box=key).status_code == 200
    assert _post(login, player, club, copy, op="restore", box=key).status_code == 200
    url = reverse("play_tracker:play_copy", args=[club.slug, copy.pk])
    assert "Restore by spending" not in login(player).get(url).content.decode()
