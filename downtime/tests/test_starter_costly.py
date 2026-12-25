import pytest

from accounts.club_seeding import seed_new_club
from accounts.models import Club
from downtime import services
from downtime.models import AdventurePrompt, DowntimeAction
from downtime.starter import seed_bricked_up_door, seed_night_watch, seed_salt_wagons

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded(club):
    seed_new_club(club)
    return club


def _per_cp(action, entries=None):
    entries = list(entries if entries is not None else action.entries.all())
    total = sum(e.weight for e in entries)
    value = sum(
        e.weight * (e.coins + sum(r.item.value_cp * r.quantity for r in e.items.all()))
        for e in entries
    )
    return value / total


@pytest.mark.story("U1275")
def test_night_watch(seeded):
    action = seed_night_watch(seeded)
    assert (action.name, action.cost, action.is_starter, action.per_week_limit) == (
        "Night Watch on the Wall",
        3,
        True,
        None,
    )
    assert sum(e.weight for e in action.entries.all()) == 100
    assert action.entries.filter(items__isnull=False).count() == 2


@pytest.mark.story("U1276")
def test_salt_wagons(seeded):
    action = seed_salt_wagons(seeded)
    assert (action.name, action.cost, action.is_starter, action.per_week_limit) == (
        "Guard the Salt Wagons",
        5,
        True,
        1,
    )
    assert sum(e.weight for e in action.entries.all()) == 100
    assert action.entries.filter(items__isnull=False).count() == 3


@pytest.mark.story("U1276")
def test_bare_club_uses_coin_fallback():
    club = Club.objects.create(name="Bare", slug="bare")
    watch, wagons = seed_night_watch(club), seed_salt_wagons(club)
    assert not watch.entries.filter(items__isnull=False).exists()
    assert _per_cp(watch) == 4800
    assert _per_cp(wagons) == 12000


@pytest.mark.story("U1277")
def test_value_per_point_rises_with_cost(seeded):
    from downtime.starter import seed_odd_jobs

    odd = seed_odd_jobs(seeded)
    door = seed_bricked_up_door(seeded)
    open_wheel = (
        AdventurePrompt.objects.get(action=door, is_root=True).choices.order_by("order").first()
    )
    door_open = _per_cp(door, open_wheel.outcome.entries.all())
    watch, wagons = seed_night_watch(seeded), seed_salt_wagons(seeded)
    values = [
        _per_cp(odd) / odd.cost,
        door_open / door.cost,
        _per_cp(watch) / watch.cost,
        _per_cp(wagons) / wagons.cost,
    ]
    assert values == sorted(values) and len(set(values)) == 4
    assert round(_per_cp(odd)) == 1470
    assert round(door_open) == 3095
    assert round(_per_cp(watch)) == 4800
    assert round(_per_cp(wagons)) == 12000


@pytest.mark.story("U1278")
def test_door_hints_differ_and_gated_wheels_keep_value(seeded, character):

    character.strength = character.wisdom = 14
    character.save()
    door = seed_bricked_up_door(seeded)
    choices = list(AdventurePrompt.objects.get(action=door, is_root=True).choices.order_by("order"))
    for choice in choices:
        icons = services.choice_awards(choice, character).icons
        assert len(icons) == 4 and len(set(icons)) == 4
    for choice, target in zip(choices[1:], (4250, 4650), strict=True):
        assert abs(_per_cp(door, choice.outcome.entries.all()) - target) <= target * 0.1


@pytest.mark.story("U1279")
def test_weekly_limits(seeded):
    seed_night_watch(seeded), seed_salt_wagons(seeded), seed_bricked_up_door(seeded)
    limits = dict(DowntimeAction.objects.filter(club=seeded).values_list("name", "per_week_limit"))
    assert limits["The Bricked-Up Door"] == 1
    assert limits["Guard the Salt Wagons"] == 1
    assert limits["Night Watch on the Wall"] is None
