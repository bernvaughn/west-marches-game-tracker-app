from accounts.models import User

from .services import Line, record

STARTING_COINS = {"Aria Windrunner": 5000, "Borin Stonefist": 2000}


def seed(club):
    from player_characters.models import Character

    gm = User.objects.get(email="gm@example.com")
    for name, coins in STARTING_COINS.items():
        character = Character.objects.get(club=club, name=name)
        if not character.ledger_entries.exists():
            record(character, "award", [Line(coins=coins)], note="Starting coins", actor=gm)


PARCELS = {
    "Dragon's hoard": ("shared", True, 5000, [("Healing potion", 2)]),
    "Goblin hoard": ("each", False, 1500, [("Healing potion", 1), ("Torch", 2)]),
    "Wolf den spoils": ("each", False, 200, [("Wolf pelt", 2)]),
}

PARCEL_PLACES = {"Wolf den spoils": "Wolf Den"}


def seed_parcels(club):
    from items.models import Item
    from map.models import Location

    from .models import LootParcel, LootParcelLine

    gm = User.objects.get(email="gm@example.com")
    for name, (kind, one_time, coins, lines) in PARCELS.items():
        place = Location.objects.filter(tile__map__club=club, name=PARCEL_PLACES.get(name)).first()
        parcel, created = LootParcel.objects.get_or_create(
            club=club,
            name=name,
            defaults={
                "kind": kind,
                "one_time": one_time,
                "coins": coins,
                "created_by": gm,
                "location": place,
            },
        )
        if place and parcel.location_id is None:
            parcel.location = place
            parcel.save(update_fields=["location"])
        if not created:
            continue
        for item_name, quantity in lines:
            item = Item.objects.get(club=club, name=item_name)
            LootParcelLine.objects.create(parcel=parcel, item=item, quantity=quantity)
