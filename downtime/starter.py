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

# When a club lacks an item, the entry pays quantity x price in coins instead (cp).
FALLBACK_PRICES = {
    "Potion of Healing": 5000,
    "Healer's Kit": 500,
    "Crowbar": 200,
    "Thieves' Tools": 2500,
    "Lantern, Hooded": 500,
}

# (label, hint, gate_ability, [(weight, label, coins in cp, item name or None, quantity)])
BRICKED_UP_DOOR_CHOICES = [
    (
        "Take the bricks out one by one",
        "slow and steady",
        None,
        [
            (10, "An empty alcove and a mouse", 800, None, 0),
            (45, "A mason's forgotten tools", 2000, "Crowbar", 1),
            (30, "A field medic's pack", 3000, "Healer's Kit", 1),
            (15, "A healer's shelf, still stocked", 1500, "Potion of Healing", 1),
        ],
    ),
    (
        "Put your shoulder to it",
        "faster, pays better",
        "strength",
        [
            (10, "The wall wins the first round", 1000, None, 0),
            (40, "A mason's forgotten tools", 2800, "Crowbar", 1),
            (35, "A smuggler's stash", 2500, "Thieves' Tools", 1),
            (15, "A healer's shelf, still stocked", 3000, "Potion of Healing", 1),
        ],
    ),
    (
        "Listen at the wall first",
        "a chance at something better",
        "wisdom",
        [
            (10, "Only the wind", 1000, None, 0),
            (40, "A lantern left burning low", 2500, "Lantern, Hooded", 1),
            (30, "A field medic's pack", 4000, "Healer's Kit", 1),
            (20, "A healer's shelf, fully stocked", 0, "Potion of Healing", 2),
        ],
    ),
]

NIGHT_WATCH_DESCRIPTION = (
    "The town watch is short a pair of eyes. Stand a night on the wall and keep what the "
    "captain hands out at dawn."
)

# (weight, label, flavour, coins in cp, item name or None, quantity)
NIGHT_WATCH_ENTRIES = [
    (15, "A quiet night", "Nothing stirs but the bats.", 1500, None, 0),
    (35, "A cold, long watch", "You earn every coin of it.", 3000, None, 0),
    (25, "A sneak thief on the rope", "You keep the tools they drop.", 3500, "Thieves' Tools", 1),
    (
        15,
        "The captain's thanks",
        "The captain shares the watch's stores.",
        2500,
        "Potion of Healing",
        1,
    ),
    (10, "A smuggler's purse, handed in", "The reward is generous.", 9000, None, 0),
]

SALT_WAGONS_DESCRIPTION = (
    "A salt merchant needs guards for the week's run to the coast and back. It is hard, slow "
    "work, and it pays like it."
)

SALT_WAGONS_ENTRIES = [
    (10, "Rain, mud and a broken axle", "The merchant pays half and grumbles.", 4000, None, 0),
    (30, "A quiet road", "Full pay, and no one hurt.", 8000, None, 0),
    (
        30,
        "Bandits driven off",
        "The merchant adds a potion to your pay.",
        10000,
        "Potion of Healing",
        1,
    ),
    (
        20,
        "The merchant's bonus",
        "A fast run, a fat purse and a kit for the road.",
        14000,
        "Healer's Kit",
        1,
    ),
    (10, "A share of the cargo", "You are paid like a partner.", 8000, "Potion of Healing", 2),
]


def _items_by_name(club, rows):
    names = {row[-2] for row in rows if row[-2]}
    return {i.name: i for i in Item.objects.filter(club=club, name__in=names)}


def _make_entry(action, items, to_link, row, order, outcome=None, flavour=""):
    weight, label, coins, item_name, quantity = row
    item = items.get(item_name) if item_name else None
    if item_name and item is None:
        coins += quantity * FALLBACK_PRICES[item_name]
    entry = DowntimeEntry.objects.create(
        action=action,
        outcome=outcome,
        label=label,
        weight=weight,
        flavour=flavour,
        coins=coins,
        order=order,
    )
    if item:
        to_link.append(DowntimeEntryItem(entry=entry, item=item, quantity=quantity))


def _seed_simple(club, name, description, cost, entries, **extra):
    items = _items_by_name(club, entries)
    to_link = []
    with transaction.atomic():
        action = DowntimeAction.objects.create(
            club=club, name=name, description=description, cost=cost, is_starter=True, **extra
        )
        for order, (weight, label, flavour, coins, item_name, qty) in enumerate(entries):
            _make_entry(
                action, items, to_link, (weight, label, coins, item_name, qty), order, None, flavour
            )
        DowntimeEntryItem.objects.bulk_create(to_link)
    return action


def seed_night_watch(club):
    return _seed_simple(
        club, "Night Watch on the Wall", NIGHT_WATCH_DESCRIPTION, 3, NIGHT_WATCH_ENTRIES
    )


def seed_salt_wagons(club):
    return _seed_simple(
        club,
        "Guard the Salt Wagons",
        SALT_WAGONS_DESCRIPTION,
        5,
        SALT_WAGONS_ENTRIES,
        per_week_limit=1,
    )


def seed_bricked_up_door(club):
    items = _items_by_name(club, [r for c in BRICKED_UP_DOOR_CHOICES for r in c[3]])
    to_link = []
    with transaction.atomic():
        action = DowntimeAction.objects.create(
            club=club,
            name="The Bricked-Up Door",
            description=BRICKED_UP_DOOR_TEXT,
            cost=2,
            is_starter=True,
            per_week_limit=1,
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
            for row_order, row in enumerate(rows):
                _make_entry(action, items, to_link, row, row_order, outcome)
        DowntimeEntryItem.objects.bulk_create(to_link)
    return action
