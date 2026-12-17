import random

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from downtime import services
from downtime.models import DowntimeEntry
from downtime.wheel import wheel_payload

pytestmark = [pytest.mark.django_db, pytest.mark.story("U527")]


def roll_result(character, action, entry, roll):
    from downtime.models import DowntimeResult

    return DowntimeResult.objects.create(character=character, action=action, entry=entry, roll=roll)


def test_pick_matches_random_choices_for_each_seed(action):
    entries = [
        DowntimeEntry.objects.create(action=action, label=f"E{i}", weight=w, order=i)
        for i, w in enumerate([1, 3, 5, 11])
    ]
    weights = [e.weight for e in entries]
    for seed in range(2000):
        expected = random.Random(seed).choices(entries, weights=weights, k=1)[0]
        entry, roll = services._weighted_pick(random.Random(seed), entries)
        assert entry == expected
        assert 0 <= roll < 1


def test_pick_frequencies_follow_weights(action):
    weights = [1, 3, 5, 11]
    entries = [
        DowntimeEntry.objects.create(action=action, label=f"E{i}", weight=w, order=i)
        for i, w in enumerate(weights)
    ]
    rng = random.Random(1)
    counts = {e.pk: 0 for e in entries}
    for _ in range(20000):
        counts[services._weighted_pick(rng, entries)[0].pk] += 1
    for e in entries:
        assert abs(counts[e.pk] / 20000 - e.weight / sum(weights)) < 0.015


def test_spend_stores_roll(character, action, entries, player):
    services.award(character, 2)
    result = services.spend(character, action, player, random.Random(3))
    assert 0 <= result.roll < 1


@pytest.fixture
def pair(character, action, entries):
    return entries


def test_close_to_better_previous_slice(character, action, pair):
    p = wheel_payload(roll_result(character, action, pair[1], 0.76))
    assert p["has_roll"]
    assert p["close"] == {"side": "prev", "index": 0, "neighbour_label": "Bread"}


def test_close_wraps_to_next(character, action, pair):
    p = wheel_payload(roll_result(character, action, pair[1], 0.99))
    assert p["close"]["side"] == "next" and p["close"]["index"] == 0


def test_middle_roll_is_not_close(character, action, pair):
    assert wheel_payload(roll_result(character, action, pair[1], 0.875))["close"] is None


def test_worse_neighbour_is_not_close(character, action, pair):
    assert wheel_payload(roll_result(character, action, pair[0], 0.74))["close"] is None


def test_secret_neighbour_is_hidden(character, action, pair):
    pair[0].shown = False
    pair[0].save()
    p = wheel_payload(roll_result(character, action, pair[1], 0.76))
    assert p["close"]["neighbour_label"] == "something better"


def test_null_roll_keeps_old_landing(character, action, pair):
    p = wheel_payload(roll_result(character, action, pair[1], None))
    assert not p["has_roll"] and p["close"] is None
    assert p["final_rotation"] == pytest.approx((-315) % 360)


def test_roll_outside_chosen_slice_is_ignored(character, action, pair):
    p = wheel_payload(roll_result(character, action, pair[1], 0.1))
    assert not p["has_roll"] and p["close"] is None


def test_pointer_lands_inside_slice(character, action, pair):
    p = wheel_payload(roll_result(character, action, pair[1], 0.76))
    s = p["slices"][1]
    assert s["start"] < (-p["final_rotation"]) % 360 < s["end"]


def modal(login, player, club, result):
    url = reverse("downtime:replay", args=[club.slug, result.pk])
    html = login(player).get(url, HTTP_HX_REQUEST="true").content.decode()
    return BeautifulSoup(html, "html.parser")


def test_modal_shows_close_line(login, player, club, character, action, pair):
    soup = modal(login, player, club, roll_result(character, action, pair[1], 0.76))
    assert len(soup.select("path[data-near-miss]")) == 1
    line = soup.select_one("[data-wheel-close][role=status]")
    assert line.text.strip() == "So close! It nearly stopped on Bread."


def test_modal_without_close_has_no_line(login, player, club, character, action, pair):
    soup = modal(login, player, club, roll_result(character, action, pair[1], 0.875))
    assert not soup.select("path[data-near-miss]") and not soup.select("[data-wheel-close]")


def test_adventure_choose_and_finish_store_roll(club, player, character, action):
    from downtime import models

    services.award(character, 10)
    for method in ("choose", "finish"):
        adventure = models.DowntimeAction.objects.create(club=club, name=f"A-{method}", cost=1)
        root = models.AdventurePrompt.objects.create(action=adventure, text="Go", is_root=True)
        outcome = models.AdventureOutcome.objects.create(action=adventure)
        choice = models.AdventureChoice.objects.create(
            prompt=root, label="Pick", order=0, outcome=outcome
        )
        models.DowntimeEntry.objects.create(action=adventure, outcome=outcome, label="R", weight=2)
        run = services.start_run(
            character, adventure, player.user if hasattr(player, "user") else player
        )
        fn = getattr(services, method)
        result = fn(character, run.pk, root.pk, choice.pk, player, random.Random(5))
        result = getattr(result, "result", result)
        assert 0 <= result.roll < 1
