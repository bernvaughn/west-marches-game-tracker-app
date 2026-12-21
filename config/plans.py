"""Plan names, limits, prices and features. Edit them here. No payment processing."""

FREE = "free"
PLUS = "plus"
MAX = "max"
UNLIMITED = "unlimited"
PLAN_ORDER = (FREE, PLUS, MAX, UNLIMITED)

PLAN_NAMES = {FREE: "Free", PLUS: "Plus", MAX: "Max", UNLIMITED: "Unlimited"}

RESOURCES = ("clubs", "players", "characters", "items", "town")
CLUB_RESOURCES = ("players", "characters", "items", "town")

# singular, plural
RESOURCE_LABELS = {
    "clubs": ("club", "clubs"),
    "players": ("player", "players"),
    "characters": ("character", "characters"),
    "items": ("item", "items"),
    "town": ("town entry", "town entries"),
}

# None means no limit.
LIMITS = {
    FREE: {"clubs": 1, "players": 10, "characters": 15, "items": 250, "town": 30},
    PLUS: {"clubs": 3, "players": 50, "characters": 150, "items": 1000, "town": 300},
    MAX: {"clubs": 10, "players": 500, "characters": 5000, "items": 10000, "town": 3000},
    UNLIMITED: dict.fromkeys(RESOURCES),
}

PRICES = {FREE: "$0", PLUS: "$3 a month", MAX: "$10 a month"}
PRICE_NOTE = "Prices are tentative and may change."

# New plan steps for downtime actions
PLAN_FEATURES = (
    "quests", "map", "pets", "newsletter", "adventures", "agent_access",
    "downtime_action_points", "downtime_actions", "spinning_wheel", "request_downtime_points"
)

FEATURES = {
    FREE: frozenset(),
    PLUS: frozenset(PLAN_FEATURES),
    MAX: frozenset(PLAN_FEATURES),
    UNLIMITED: frozenset(PLAN_FEATURES),
}

ADDS = {
    FREE: "Sessions, shops, characters, downtime, stats and the fallen for one small club.",
    PLUS: "Quests, the map, pets, the newsletter, adventures, agent access, downtime action points, downtime actions, spinning wheel, request downtime points.",
    MAX: "Everything in Plus, with room for many large clubs, downtime action points, downtime actions, spinning wheel, request downtime points.",
    UNLIMITED: "No limits. The site admin sets this plan, downtime action points, downtime actions, spinning wheel, request downtime points.",
}

ARCHIVE_DAYS = 30
TRANSFER_ACCEPT_DAYS = 7
TRANSFER_MIN_HOURS = 24