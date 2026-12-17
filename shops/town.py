"""Town layout: one ordered set of places on one street (Round 46 contract).

Every place on the street — a shop, a live quest, a live downtime action, a club
goal, the cartographer, the graveyard — is a `Place` with a `street_position` in one
shared number space per club. `town_places` collects them with visibility
flags; `town_lots` lays them out with the same gap rules as the shops-only
street, so a shops-only club renders exactly as before (U253).

Hidden places never leave a blank lot: they are subtracted from the gap
between their visible neighbours, except a shop hidden as `closed`, which
keeps today's behaviour so the shop section never moves.

This module is pure layout: views and templates (T3/T4/T9) call it.
"""

from dataclasses import dataclass

from django.db.models import Count, Sum

from accounts.features import feature_enabled
from shops.buildings import FILLER_SHAPES, Building
from shops.models import Shop, TownFixture
from shops.services import open_shops, shop_sort_key
from shops.street_kinds import STREET_KIND_FEATURE
from shops.street_positions import next_street_position

STREET_ROW = 8


def slot_gap(position, prev_position, *, min_gap, max_gap):
    """Gap before a place at `position` given the previous visible place's position.

    First place (prev_position < 0): clamp(position, 0, max_gap).
    Others: clamp(position - prev_position - 1, min_gap, max_gap).
    """
    if prev_position < 0:
        return max(0, min(position, max_gap))
    return max(min_gap, min(position - prev_position - 1, max_gap))


@dataclass(frozen=True)
class PlaceKind:
    """One kind of place on the street: label, icon, feature gate, default building.

    `sign_color` is the CSS class suffix for the kind sign's colour pair
    (defined in static/css/areas/shops.css). Text and background are set
    together so the sign never relies on colour alone.
    """

    key: str
    label: str
    icon: str
    feature: str
    default_building: str
    sign_color: str


# Kind registry in default street order. Colours belong to the signs story (T9).
KINDS = {
    "shop": PlaceKind("shop", "Shop", "shop", "shops", Building.GENERAL_STORE, "warning"),
    "quest": PlaceKind("quest", "Quest", "journal-text", "quests", Building.GUILD_HALL, "ocean"),
    "downtime": PlaceKind(
        "downtime", "Downtime", "hourglass-split", "downtime", Building.INN, "stall"
    ),
    "goal": PlaceKind("goal", "Club goal", "hammer", "goals", Building.GUILD_HALL, "goal"),
    "cartographer": PlaceKind(
        "cartographer", "Cartographer", "map", "map", Building.TOWER, "violet"
    ),
    "graveyard": PlaceKind(
        "graveyard", "Graveyard", "flower1", "graveyard", Building.CHAPEL, "slate"
    ),
    "stall": PlaceKind("stall", "Player stall", "basket", "shops", "player_stall", "rose"),
}
KIND_ORDER = tuple(KINDS)
PLACE_COLORS = {
    "quest": "ocean",
    "downtime": "forest",
    "goal": "ember",
    "cartographer": "violet",
    "graveyard": "slate",
}

# Fixed places (TownFixture kinds) and their default buildings (U247/U248).
FIXTURE_DEFAULTS = {
    "cartographer": Building.TOWER,
    "graveyard": Building.CHAPEL,
}


@dataclass
class Place:
    """One place on the street, with its visibility on a given day."""

    kind: str
    obj: object
    id: int | None
    name: str
    building: str
    position: int
    visible: bool
    hidden_reason: str = ""
    sort_key: tuple = ()
    percent: int | None = None

    @property
    def dom_id(self):
        """`town-<kind>-<id>`; fixtures are `town-cartographer` / `town-graveyard`."""
        if self.id is None:
            return f"town-{self.kind}"
        return f"town-{self.kind}-{self.id}"


@dataclass
class Lot:
    """One street lot: a place, a player stall, or a blank filler lot."""

    kind: str
    place: Place | None = None
    stall: object | None = None
    shape: str | None = None
    is_favorite: bool = False

    @property
    def dom_id(self):
        if self.place is not None:
            return self.place.dom_id
        if self.stall is not None:
            return f"town-stall-{self.stall.pk}"
        return ""

    @property
    def shop(self):
        return self.place.obj if self.place is not None and self.kind == "shop" else None

    @property
    def color(self):
        return self.shop.color if self.shop is not None else PLACE_COLORS.get(self.kind, "")

    @property
    def place_kind(self):
        """The ``PlaceKind`` for this lot's kind; blank lots have none."""
        return KINDS.get(self.kind)

    @property
    def is_blank(self):
        return self.place is None and self.stall is None

    @property
    def building(self):
        if self.place is not None:
            return self.place.building
        if self.stall is not None:
            return "player_stall"
        return self.shape

    @property
    def name(self):
        if self.place is not None:
            return self.place.name
        if self.stall is not None:
            return getattr(self.stall, "name", "")
        return ""


def town_fixtures(club):
    """Create the club's missing fixed places; return both rows in kind order.

    Idempotent: existing rows (and their building and position) are kept.
    A missing row is appended after the club's current last place.
    Sends one query when both rows exist.
    """
    existing = {
        f.kind: f
        for f in TownFixture.objects.for_club(club).filter(kind__in=FIXTURE_DEFAULTS)
    }
    for kind, building in FIXTURE_DEFAULTS.items():
        if kind not in existing:
            existing[kind], _created = TownFixture.objects.get_or_create(
                club=club,
                kind=kind,
                defaults={"building": building, "street_position": next_street_position(club)},
            )
    return [existing[kind] for kind in FIXTURE_DEFAULTS]


def _quest_visible(club, quest, today):
    """A quest building shows when the quest is live and not full (same rule as the board)."""
    if not feature_enabled(club, KINDS["quest"].feature):
        return False, "feature_off"
    status = quest.status_on(today)
    if status != "live":
        return False, status
    if quest.max_completions is not None and quest.done >= quest.max_completions:
        return False, "full"
    return True, ""


def _goal_percents(goals):
    """`{goal_id: percent}` for open goals in three queries, whatever their number."""
    from goals.models import GoalGift, GoalGiftItem, GoalItemNeed
    from goals.progress import Need, goal_percent

    if not goals:
        return {}
    ids = [g.pk for g in goals]
    totals = {
        row["goal"]: row
        for row in GoalGift.objects.filter(goal__in=ids)
        .values("goal")
        .annotate(coins=Sum("coins"), points=Sum("points"))
    }
    given = {
        (row["gift__goal"], row["item"]): row["total"]
        for row in GoalGiftItem.objects.filter(gift__goal__in=ids)
        .values("gift__goal", "item")
        .annotate(total=Sum("quantity"))
    }
    item_needs = {}
    for row in GoalItemNeed.objects.filter(goal__in=ids).values("goal", "item", "quantity"):
        item_needs.setdefault(row["goal"], []).append(row)
    percents = {}
    for goal in goals:
        total = totals.get(goal.pk, {})
        needs = []
        if goal.coins_needed > 0:
            coins = total.get("coins") or 0
            needs.append(
                Need("coins", "Coins", goal.coins_needed, coins, 0, coins >= goal.coins_needed)
            )
        for row in item_needs.get(goal.pk, []):
            have = given.get((goal.pk, row["item"]), 0)
            needs.append(
                Need("item", "", row["quantity"], have, 0, have >= row["quantity"], row["item"])
            )
        if goal.points_needed > 0:
            points = total.get("points") or 0
            needs.append(
                Need(
                    "points", "Points", goal.points_needed, points, 0, points >= goal.points_needed
                )
            )
        percents[goal.pk] = goal_percent(goal, needs)
    return percents


def town_places(club, today):
    """Every place on the club's street for `today`, sorted in street order.

    Each place carries `visible` and `hidden_reason` (`feature_off`, `closed`,
    `upcoming`, `ended` or `full`). Hidden places stay in the list so the
    editor can show them; `town_lots` skips them.
    """
    from downtime.models import DowntimeAction
    from goals.models import ClubGoal
    from quests.models import Quest

    places = []

    open_shop_ids = set(open_shops(club, today).values_list("pk", flat=True))
    for shop in Shop.objects.for_club(club):
        if not feature_enabled(club, KINDS["shop"].feature):
            visible, reason = False, "feature_off"
        elif shop.pk not in open_shop_ids:
            visible, reason = False, "closed"
        else:
            visible, reason = True, ""
        places.append(
            Place(
                kind="shop",
                obj=shop,
                id=shop.pk,
                name=shop.name,
                building=shop.building,
                position=shop.street_position,
                visible=visible,
                hidden_reason=reason,
                sort_key=(shop.street_position, 0, *shop_sort_key(shop)[1:]),
            )
        )

    for quest in Quest.objects.for_club(club).annotate(done=Count("completions")):
        visible, reason = _quest_visible(club, quest, today)
        places.append(
            Place(
                kind="quest",
                obj=quest,
                id=quest.pk,
                name=quest.name,
                building=quest.building,
                position=quest.street_position,
                visible=visible,
                hidden_reason=reason,
                sort_key=(
                    quest.street_position,
                    KIND_ORDER.index("quest"),
                    quest.name.casefold(),
                    quest.pk,
                ),
            )
        )

    for action in DowntimeAction.objects.for_club(club):
        if not feature_enabled(club, KINDS["downtime"].feature):
            visible, reason = False, "feature_off"
        elif action.status_on(today) != "live":
            visible, reason = False, action.status_on(today)
        else:
            visible, reason = True, ""
        places.append(
            Place(
                kind="downtime",
                obj=action,
                id=action.pk,
                name=action.name,
                building=action.building,
                position=action.street_position,
                visible=visible,
                hidden_reason=reason,
                sort_key=(
                    action.street_position,
                    KIND_ORDER.index("downtime"),
                    action.name.casefold(),
                    action.pk,
                ),
            )
        )

    goals = list(ClubGoal.objects.for_club(club))
    goals_on = feature_enabled(club, KINDS["goal"].feature)
    percents = _goal_percents([g for g in goals if g.status == "open"]) if goals_on else {}
    for goal in goals:
        if not goals_on:
            visible, reason = False, "feature_off"
        elif goal.status == "closed":
            visible, reason = False, "closed"
        else:
            visible, reason = True, ""
        is_open = goal.status == "open"
        places.append(
            Place(
                kind="goal",
                obj=goal,
                id=goal.pk,
                name=goal.name,
                building="building_site" if is_open else goal.building,
                position=goal.street_position,
                visible=visible,
                hidden_reason=reason,
                sort_key=(
                    goal.street_position,
                    KIND_ORDER.index("goal"),
                    goal.name.casefold(),
                    goal.pk,
                ),
                percent=percents.get(goal.pk) if is_open else None,
            )
        )

    for fixture in town_fixtures(club):
        kind = KINDS[fixture.kind]
        visible = feature_enabled(club, kind.feature)
        places.append(
            Place(
                kind=fixture.kind,
                obj=fixture,
                id=None,
                name=kind.label,
                building=fixture.building,
                position=fixture.street_position,
                visible=visible,
                hidden_reason="" if visible else "feature_off",
                sort_key=(
                    fixture.street_position,
                    KIND_ORDER.index(fixture.kind),
                    kind.label.casefold(),
                    0,
                ),
            )
        )

    places.sort(key=lambda p: p.sort_key)
    return places


def town_lots(places, stalls=(), *, min_gap=0, max_gap=2, stall_gap=1, per_row=STREET_ROW):
    """Lay out the street: visible places in order, then stalls, padded to whole rows.

    Gap before a visible place comes from `slot_gap` on its position minus the
    hidden places since the previous visible place. A shop hidden as `closed`
    is not subtracted (today's behaviour, U253); every other hidden place is,
    so hidden quests, actions and fixtures leave no blank lot.
    """
    places = sorted(places, key=lambda p: p.sort_key)
    stalls = list(stalls)
    visible = [p for p in places if p.visible]
    if not visible and not stalls:
        return []
    items, prev, hidden_between = [], -1, 0
    for place in places:
        if not place.visible:
            if not (place.kind == "shop" and place.hidden_reason == "closed"):
                hidden_between += 1
            continue
        position = place.position - hidden_between
        gap = slot_gap(position, prev, min_gap=min_gap, max_gap=max_gap)
        items.extend([None] * gap)
        items.append(place)
        prev = position
        hidden_between = 0
    if stalls and visible:
        items.extend([None] * max(stall_gap, min_gap))
    for i, stall in enumerate(stalls):
        if i:
            items.extend([None] * min_gap)
        items.append(stall)
    size = -(-len(items) // per_row) * per_row
    items.extend([None] * (size - len(items)))
    lots = []
    for i, item in enumerate(items):
        shape = FILLER_SHAPES[(i * 7 + 3) % len(FILLER_SHAPES)]
        if item is None:
            lots.append(Lot(kind="", shape=shape))
        elif isinstance(item, Place):
            lots.append(Lot(kind=item.kind, place=item, shape=shape))
        else:
            lots.append(Lot(kind="stall", stall=item, shape=shape))
    return lots


def kind_feature_agrees_with_street_kinds():
    """True when the registry's feature matches `street_kinds` for the shared kinds."""
    return all(KINDS[kind].feature == feature for kind, feature in STREET_KIND_FEATURE.items())