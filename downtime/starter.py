"""Starter content for a new club."""

from items.models import Item

from .models import DowntimeAction, DowntimeEntry, DowntimeEntryItem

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


def seed_bricked_up_door(club):
    return None
