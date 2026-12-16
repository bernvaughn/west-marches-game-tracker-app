"""One shared street position space across every kind of place (Round 46).

Shops, quests, downtime actions and town fixtures and club goals each keep their own
`street_position` integer; the numbers share one space per club. New rows
append after the club's highest existing position.
"""

from django.apps import apps
from django.db.models import Max

# Every model that owns a street_position, as "app_label.ModelName". Resolved
# lazily so this module can be imported from any app's models without cycles.
_POSITION_MODELS = (
    "shops.Shop",
    "quests.Quest",
    "downtime.DowntimeAction",
    "shops.TownFixture",
    "goals.ClubGoal",
)


def next_street_position(club) -> int:
    """One past the club's highest street position across all place kinds.

    Returns 0 when the club has no place yet.
    """
    highest = -1
    for label in _POSITION_MODELS:
        model = apps.get_model(label)
        value = model.objects.for_club(club).aggregate(max_pos=Max("street_position"))["max_pos"]
        if value is not None and value > highest:
            highest = value
    return highest + 1


def first_free_street_position(club) -> int:
    """The smallest position from 0 that no place of the club uses.

    Every row counts, closed goals and closed shops included.
    """
    used = set()
    for label in _POSITION_MODELS:
        model = apps.get_model(label)
        used.update(model.objects.for_club(club).values_list("street_position", flat=True))
    position = 0
    while position in used:
        position += 1
    return position
