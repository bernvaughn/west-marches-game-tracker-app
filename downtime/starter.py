"""Starter content for a new club."""

from django.db import transaction

from items.models import Item

from .models import (
    AdventureChoice,
    AdventureOutcome,
    AdventurePrompt,
    DowntimeAction,
    DowntimeEntry,
    DowntimeEntryItem,
)

ODD_JOBS_DESCRIPTION = (
    "Someone always needs a hand: a roof to patch, a cart to unload, a message to run "
    "across town. Spend a day making yourself useful and see what it pays."
)

# (weight, label, flavour, coins in cp)
ODD_JOBS_ENTRIES = [
    (10, "A slow day", "One small errand, paid in coppers.", 200),
    (40, "Honest work", "Honest work, honest pay.", 500),
    (25, "Double pay", "A merchant is short-handed and pays double.", 1000),
    (10, "A grateful patron", "You did a favour for someone with deep pockets.", 2500),
    (15, "Paid in stock", "The apothecary pays you in stock.", 5000),
]


def seed_odd_jobs(club):
    action = DowntimeAction.objects.create(
        club=club,
        name="Odd Jobs Around Town",
        description=ODD_JOBS_DESCRIPTION,
        cost=1,
        is_starter=True,
    )
    potion = Item.objects.filter(club=club, name="Potion of Healing").first()
    for order, (weight, label, flavour, coins) in enumerate(ODD_JOBS_ENTRIES):
        stock = label == "Paid in stock" and potion is not None
        entry = DowntimeEntry.objects.create(
            action=action,
            label=label,
            weight=weight,
            flavour=flavour,
            coins=0 if stock else coins,
            order=order,
        )
        if stock:
            DowntimeEntryItem.objects.create(entry=entry, item=potion, quantity=1)
    return action


BRICKED_UP_DOOR_TEXT = (
    "The innkeeper's cellar has a bricked-up doorway behind the ale barrels. Nobody remembers "
    "who sealed it or why. She will pay you to find out what is behind it, and you keep what "
    "you find."
)

# Potion of Healing is not in a new club's items, so each potion is paid as 5000 cp.
# (label, hint, gate_ability, [(weight, label, coins in cp, item name or None)])
BRICKED_UP_DOOR_CHOICES = [
    (
        "Take the bricks out one by one",
        "slow and steady",
        None,
        [
            (10, "An empty alcove and a mouse", 800, None),
            (45, "A forgotten cash box", 2500, None),
            (30, "A smuggler's stash", 4000, None),
            (15, "A healer's shelf, still stocked", 6500, None),
        ],
    ),
    (
        "Put your shoulder to it",
        "faster, pays better",
        "strength",
        [
            (10, "The wall wins the first round", 1000, None),
            (40, "A forgotten cash box", 3000, None),
            (35, "A smuggler's stash", 5000, None),
            (15, "A healer's shelf, still stocked", 8000, None),
        ],
    ),
    (
        "Listen at the wall first",
        "a chance at something better",
        "wisdom",
        [
            (10, "Only the wind", 1000, None),
            (40, "A forgotten cash box", 3000, None),
            (30, "A field medic's pack", 4000, "Healer's Kit"),
            (20, "A healer's shelf, fully stocked", 10000, None),
        ],
    ),
]


def seed_bricked_up_door(club):
    with transaction.atomic():
        action = DowntimeAction.objects.create(
            club=club,
            name="The Bricked-Up Door",
            description=BRICKED_UP_DOOR_TEXT,
            cost=2,
            is_starter=True,
        )
        prompt = AdventurePrompt.objects.create(
            action=action, text=BRICKED_UP_DOOR_TEXT, order=0, is_root=True
        )
        for order, (label, hint, ability, rows) in enumerate(BRICKED_UP_DOOR_CHOICES):
            outcome = AdventureOutcome.objects.create(action=action)
            gate = (
                {"gate_kind": "ability", "gate_ability": ability, "gate_min": 13} if ability else {}
            )
            AdventureChoice.objects.create(
                prompt=prompt, label=label, hint=hint, order=order, outcome=outcome, **gate
            )
            for row_order, (weight, row_label, coins, item_name) in enumerate(rows):
                entry = DowntimeEntry.objects.create(
                    action=action,
                    outcome=outcome,
                    label=row_label,
                    weight=weight,
                    coins=coins,
                    order=row_order,
                )
                item = Item.objects.filter(club=club, name=item_name).first() if item_name else None
                if item:
                    DowntimeEntryItem.objects.create(entry=entry, item=item, quantity=1)
    return action
