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
PRICE_NOTE = "Prices and limits are tentative."

PLAN_FEATURES = ("quests", "map", "pets", "newsletter", "adventures", "agent_access")
FEATURES = {
    FREE: frozenset(),
    PLUS: frozenset(PLAN_FEATURES),
    MAX: frozenset(PLAN_FEATURES),
    UNLIMITED: frozenset(PLAN_FEATURES),
}

ADDS = {
    FREE: "Sessions, shops, characters, downtime, stats and the fallen for one small club.",
    PLUS: "Quests, the map, pets, the newsletter, adventures and agent access.",
    MAX: "Everything in Plus, with room for many large clubs.",
    UNLIMITED: "No limits. The site admin sets this plan.",
}

ARCHIVE_DAYS = 30
TRANSFER_ACCEPT_DAYS = 7
TRANSFER_MIN_HOURS = 24


def _format(value):
    return "No limit" if value is None else f"{value:,}"


PLANS = [
    {
        "key": key,
        "name": PLAN_NAMES[key],
        "price": PRICES[key],
        "summary": ADDS[key],
        "limits": [
            ("Clubs", _format(LIMITS[key]["clubs"])),
            ("Players per club", _format(LIMITS[key]["players"])),
            ("Characters per club", _format(LIMITS[key]["characters"])),
            ("Items per club", _format(LIMITS[key]["items"])),
            ("Town entries per club", _format(LIMITS[key]["town"])),
        ],
    }
    for key in (FREE, PLUS, MAX)
]
