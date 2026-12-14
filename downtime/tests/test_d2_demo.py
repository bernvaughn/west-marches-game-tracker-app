"""Tests for the demo seed (story D2) and the demo mini adventure (story D8)."""

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import User
from downtime.adventure.gates import gate_state
from downtime.models import (
    AdventureChoice,
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
)
from downtime.services import balance, choose, start_run
from items.models import Item, ItemTag
from ledger.services import Line, record
from player_characters.models import Character

pytestmark = [pytest.mark.django_db, pytest.mark.story("D2")]


def test_seed_demo_twice_makes_one_bakery():
    call_command("seed_demo", verbosity=0)
    call_command("seed_demo", verbosity=0)
    bakery = DowntimeAction.objects.get(name="Work at a bakery")
    assert bakery.entries.count() == 10
    # Scope the ten-entry assertion to the bakery only; the demo adventure
    # adds its own outcome entries.
    bakery_entry_ids = set(bakery.entries.values_list("pk", flat=True))
    assert DowntimeEntry.objects.filter(pk__in=bakery_entry_ids).count() == 10
    pins = DowntimeEntryItem.objects.filter(item__name="Golden rolling pin")
    assert pins.count() == 1 and pins.get().item.rarity == "rare"


def test_demo_adventure_is_seeded():
    """The demo adventure action exists and is live with a cost of one point."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    assert action.cost == 1
    assert action.is_live_on(timezone.localdate())


def test_demo_adventure_has_three_gates():
    """The demo adventure has item, tag, and ability gates."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    gates = AdventureChoice.objects.filter(prompt__action=action, gate_kind__isnull=False).exclude(
        gate_kind=""
    )
    kinds = {g.gate_kind for g in gates}
    assert "item" in kinds
    assert "tag" in kinds
    assert "ability" in kinds


def test_demo_adventure_has_secret_award():
    """The demo adventure outcome includes a secret (shown=False) entry."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    secret = DowntimeEntry.objects.filter(
        action=action, outcome__isnull=False, shown=False
    ).exists()
    assert secret


def test_demo_adventure_every_prompt_has_ungated_choice():
    """Every demo prompt offers at least one ungated choice."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    for prompt in action.prompts.all():
        ungated = prompt.choices.filter(gate_kind="").exists()
        assert ungated, f"Prompt {prompt.pk} has no ungated choice"


def test_demo_character_can_afford_and_play():
    """A seeded character can afford the adventure and follow the ungated route."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    aria = Character.objects.get(name="Aria Windrunner")
    # Aria has 2 starting downtime points; the action costs 1.
    assert balance(aria) >= action.cost

    root = action.prompts.filter(is_root=True).first()
    ungated = root.choices.filter(gate_kind="").first()
    assert ungated is not None
    # The ungated choice leads to a populated outcome or prompt.
    assert ungated.next_prompt_id is not None or ungated.outcome_id is not None


def test_demo_gates_against_demo_characters():
    """Check the three gates against demo characters with gate_state."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    aria = Character.objects.get(name="Aria Windrunner")  # strength 10, has Rope
    borin = Character.objects.get(name="Borin Stonefist")  # strength 17

    rope = Item.objects.get(name="Rope")
    metal_tag = ItemTag.objects.get(name="metal")

    item_gate = AdventureChoice.objects.get(prompt__action=action, gate_kind="item", gate_item=rope)
    AdventureChoice.objects.get(prompt__action=action, gate_kind="tag", gate_tag=metal_tag)
    ability_gate = AdventureChoice.objects.get(
        prompt__action=action, gate_kind="ability", gate_ability="strength"
    )

    # Aria holds Rope, so the item gate is open for her.
    record(aria, "award", [Line(rope, 1)])
    assert gate_state(aria, item_gate).state == "open"

    # Aria's strength is 10 < 14, so the ability gate is hidden for her.
    assert gate_state(aria, ability_gate).state == "hidden"

    # Borin's strength is 17 >= 14, so the ability gate is open for him.
    assert gate_state(borin, ability_gate).state == "open"


@pytest.mark.story("D8")
def test_demo_ungated_path_runs_to_outcome():
    """Run the full ungated path: Knock -> Enter -> Continue -> weighted table."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    aria = Character.objects.get(name="Aria Windrunner")
    gm = User.objects.get(email="gm@example.com")

    # Start the run
    run = start_run(aria, action, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.is_root

    # Step 1: Knock on the door (ungated) -> p2
    prompt1 = run.current_prompt
    choice1 = prompt1.choices.filter(gate_kind="").first()  # "Knock on the door"
    assert choice1 is not None
    assert choice1.next_prompt is not None
    run = choose(aria, run.id, prompt1.id, choice1.id, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.id == choice1.next_prompt_id

    # Step 2: Enter quietly (ungated) -> p4
    prompt2 = run.current_prompt
    choice2 = prompt2.choices.filter(gate_kind="", label__icontains="Enter").first()
    assert choice2 is not None
    assert choice2.next_prompt is not None
    run = choose(aria, run.id, prompt2.id, choice2.id, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.id == choice2.next_prompt_id

    # Step 3: Continue (ungated) -> outcome_a (weighted table)
    prompt3 = run.current_prompt
    choice3 = prompt3.choices.filter(gate_kind="").first()
    assert choice3 is not None
    assert choice3.outcome is not None
    result = choose(aria, run.id, prompt3.id, choice3.id, gm)
    # Result is a DowntimeResult
    assert result is not None
    assert hasattr(result, "entry")
    assert result.entry is not None
    # Entry should be from outcome_a (Wolf pelts or A cursed amulet)
    assert result.entry.label in ["Wolf pelts", "A cursed amulet"]


@pytest.mark.story("D8")
def test_demo_rope_path_runs_to_outcome():
    """Run the full rope path: Climb -> Cross -> Continue -> weighted table (outcome_e)."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    aria = Character.objects.get(name="Aria Windrunner")
    rope = Item.objects.get(name="Rope")
    gm = User.objects.get(email="gm@example.com")

    # Aria needs Rope for the item gate
    record(aria, "award", [Line(rope, 1)])

    # Start the run
    run = start_run(aria, action, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.is_root

    # Step 1: Climb the wall with rope (item gate) -> p3
    prompt1 = run.current_prompt
    choice1 = prompt1.choices.filter(gate_kind="item", gate_item=rope).first()
    assert choice1 is not None
    assert choice1.next_prompt is not None
    run = choose(aria, run.id, prompt1.id, choice1.id, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.id == choice1.next_prompt_id

    # Step 2: Cross the beam (ungated) -> p5
    prompt2 = run.current_prompt
    choice2 = prompt2.choices.filter(gate_kind="").first()  # "Cross the beam"
    assert choice2 is not None
    assert choice2.next_prompt is not None
    run = choose(aria, run.id, prompt2.id, choice2.id, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.id == choice2.next_prompt_id

    # Step 3: Continue (ungated) -> outcome_e (weighted table, mirrors outcome_a)
    prompt3 = run.current_prompt
    choice3 = prompt3.choices.filter(gate_kind="").first()
    assert choice3 is not None
    assert choice3.outcome is not None
    result = choose(aria, run.id, prompt3.id, choice3.id, gm)
    assert result is not None
    assert hasattr(result, "entry")
    assert result.entry is not None
    assert result.entry.label in ["Wolf pelts", "A cursed amulet"]


@pytest.mark.story("D8")
def test_demo_metal_path_runs_to_outcome():
    """Run the metal/tag gate path: Knock -> Force the lock -> outcome_b."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    aria = Character.objects.get(name="Aria Windrunner")
    metal_tag = ItemTag.objects.get(name="metal")
    gm = User.objects.get(email="gm@example.com")

    # Aria needs an item with the metal tag
    metal_item = Item.objects.filter(club=action.club, tags=metal_tag).first()
    if metal_item:
        record(aria, "award", [Line(metal_item, 1)])

    # Start the run
    run = start_run(aria, action, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.is_root

    # Step 1: Knock on the door (ungated) -> p2
    prompt1 = run.current_prompt
    choice1 = prompt1.choices.filter(gate_kind="", label__icontains="Knock").first()
    assert choice1 is not None
    assert choice1.next_prompt is not None
    run = choose(aria, run.id, prompt1.id, choice1.id, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.id == choice1.next_prompt_id

    # Step 2: Force the lock (tag gate) -> outcome_b
    prompt2 = run.current_prompt
    choice2 = prompt2.choices.filter(gate_kind="tag", gate_tag=metal_tag).first()
    assert choice2 is not None
    assert choice2.outcome is not None
    result = choose(aria, run.id, prompt2.id, choice2.id, gm)
    assert result is not None
    assert hasattr(result, "entry")
    assert result.entry is not None
    # Outcome B is "A pile of coins"
    assert result.entry.label == "A pile of coins"
    assert result.entry.coins == 100


@pytest.mark.story("D8")
def test_demo_strength_path_runs_to_outcome():
    """Run the strength/ability gate path: Climb -> Smash -> outcome_d."""
    call_command("seed_demo", verbosity=0)
    action = DowntimeAction.objects.get(name="Explore the old watchtower")
    borin = Character.objects.get(name="Borin Stonefist")  # strength 17
    rope = Item.objects.get(name="Rope")
    gm = User.objects.get(email="gm@example.com")

    # Borin needs Rope for the item gate to reach p3
    record(borin, "award", [Line(rope, 1)])

    # Start the run
    run = start_run(borin, action, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.is_root

    # Step 1: Climb the wall with rope (item gate) -> p3
    prompt1 = run.current_prompt
    choice1 = prompt1.choices.filter(gate_kind="item", gate_item=rope).first()
    assert choice1 is not None
    assert choice1.next_prompt is not None
    run = choose(borin, run.id, prompt1.id, choice1.id, gm)
    assert run.current_prompt is not None
    assert run.current_prompt.id == choice1.next_prompt_id

    # Step 2: Smash the wall (ability gate, strength 14) -> outcome_d
    prompt2 = run.current_prompt
    choice2 = prompt2.choices.filter(gate_kind="ability", gate_ability="strength").first()
    assert choice2 is not None
    assert choice2.outcome is not None
    result = choose(borin, run.id, prompt2.id, choice2.id, gm)
    assert result is not None
    assert hasattr(result, "entry")
    assert result.entry is not None
    # Outcome D is "A broken wall"
    assert result.entry.label == "A broken wall"
