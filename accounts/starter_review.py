"""List, keep and delete the starter pieces of a club."""

from django.db.models import ProtectedError
from django.urls import reverse

from downtime.models import DowntimeAction
from goals.models import ClubGoal
from ledger.models import LootParcel
from map import services
from map.models import HexMap, Location
from map.starter import LOCATIONS
from play_sessions.models import Rumour
from play_sessions.starter import STARTER_RUMOUR_TEXT
from quests.models import Quest
from shops.models import Shop

# kind -> (model, label, edit url name)
KINDS = {
    "downtime": (DowntimeAction, "Downtime action", "downtime:action_edit"),
    "adventure": (DowntimeAction, "Mini adventure", "downtime:adventure_builder"),
    "quest": (Quest, "Quest", "quests:edit"),
    "map": (HexMap, "Map", "map:map_edit"),
    "location": (Location, "Map location", "map:location_edit"),
    "rumour": (Rumour, "Rumor", "play_sessions:rumour_edit"),
    "goal": (ClubGoal, "Goal", "goals:edit"),
    "shop": (Shop, "Shop", "shops:manage_edit"),
}


def _pieces(club):
    """Yield (kind, object, name) for every piece that carries the mark."""
    actions = DowntimeAction.objects.filter(club=club, is_starter=True).order_by("pk")
    for action in actions:
        yield ("adventure" if action.is_adventure else "downtime"), action, action.name
    for quest in Quest.objects.filter(club=club, is_starter=True).order_by("pk"):
        yield "quest", quest, quest.name
    for hex_map in HexMap.objects.filter(club=club, is_starter=True).order_by("pk"):
        yield "map", hex_map, hex_map.name
    locations = Location.objects.filter(tile__map__club=club, is_starter=True).order_by("pk")
    for location in locations:
        yield "location", location, location.name
    for rumour in Rumour.objects.filter(club=club, is_starter=True).order_by("pk"):
        yield "rumour", rumour, rumour.text
    for goal in ClubGoal.objects.filter(club=club, is_starter=True).order_by("pk"):
        yield "goal", goal, goal.name
    for shop in Shop.objects.filter(club=club, is_starter=True).order_by("pk"):
        yield "shop", shop, shop.name


RUMOUR_PLACE = LOCATIONS[0][2]


def map_location_count(hex_map):
    return Location.objects.filter(tile__map=hex_map).count()


def location_phrase(count):
    return f"{count} location" if count == 1 else f"{count} locations"


def rumour_place_gone(club, rumour):
    """True when the starter rumour names a place that was deleted with its map."""
    from accounts.models import StarterPiece

    if rumour.text != STARTER_RUMOUR_TEXT:
        return False
    if not StarterPiece.objects.filter(club=club, key="map", status="seeded").exists():
        return False
    places = Location.objects.filter(tile__map__club=club, name__iexact=RUMOUR_PLACE)
    return not places.exists()


PARCEL_NOTE = (
    "A loot parcel is placed here. Deleting the location keeps the parcel and clears its place."
)


def _note(club, kind, obj):
    if kind == "location":
        if LootParcel.objects.filter(location=obj).exists():
            return PARCEL_NOTE
    if kind == "map":
        count = map_location_count(obj)
        if count:
            note = f"Deleting this map also deletes its {location_phrase(count)}."
            if LootParcel.objects.filter(location__tile__map=obj).exists():
                note += f" {PARCEL_NOTE}"
            return note
    if kind == "rumour" and rumour_place_gone(club, obj):
        return f"It mentions {RUMOUR_PLACE}, which is gone. Edit it to match your map."
    return ""


def starter_rows(club):
    """Return one dict per piece that still carries the starter mark."""
    return [
        {
            "kind": kind,
            "pk": obj.pk,
            "label": KINDS[kind][1],
            "can_delete": kind != "shop",
            "name": name,
            "note": _note(club, kind, obj),
            "edit_url": reverse(KINDS[kind][2], args=[club.slug, obj.pk]),
        }
        for kind, obj, name in _pieces(club)
    ]


def has_starter_marks(club):
    return any(True for _ in _pieces(club))


def get_piece(club, kind, pk):
    """Return the marked piece of the club, or None."""
    if kind not in KINDS:
        return None
    model = KINDS[kind][0]
    scope = "tile__map__club" if model is Location else "club"
    return model.objects.filter(pk=pk, is_starter=True, **{scope: club}).first()


def keep(piece):
    type(piece).objects.filter(pk=piece.pk).update(is_starter=False)


def delete(piece):
    """Delete the piece. Return an error message, or None."""
    try:
        if isinstance(piece, Location):
            tile = piece.tile
            piece.delete()
            services.prune_tile(tile)
        else:
            piece.delete()
    except ProtectedError:
        return "This piece is in use, so it cannot be deleted. Edit it instead."
    return None


def keep_all(club):
    """Clear the Starter mark on every marked piece of the club. Return how many."""
    total = 0
    for model in {entry[0] for entry in KINDS.values()}:
        scope = "tile__map__club" if model is Location else "club"
        total += model.objects.filter(is_starter=True, **{scope: club}).update(is_starter=False)
    return total
