import logging

from django.conf import settings
from django.shortcuts import render

from character_options.srd_credit import ALL_CREDITS
from config import plans as plan_config
from core.changelog import ChangelogError, load_changelog

logger = logging.getLogger(__name__)


def about(request):
    return render(request, "public/about.html", {"srd_credits": ALL_CREDITS})


_LIMIT_ROWS = (
    ("clubs", "Clubs"),
    ("players", "Players per club"),
    ("characters", "Characters per club"),
    ("items", "Items per club"),
    ("town", "Town size per club"),
)
_FEATURE_ROWS = (
    ("quests", "Quests"),
    ("map", "Map"),
    ("pets", "Pets"),
    ("newsletter", "Newsletter email"),
    ("adventures", "Mini adventures"),
    ("agent_access", "AI agent access"),
)
_MAX_NOTE = "These limits are there only to stop abuse."


def plans(request):
    cards = []
    for key in (plan_config.FREE, plan_config.PLUS, plan_config.MAX):
        limits = plan_config.LIMITS[key]
        cards.append(
            {
                "key": key,
                "name": plan_config.PLAN_NAMES[key],
                "price": plan_config.PRICES[key],
                "adds": plan_config.ADDS[key],
                "limits": [
                    (label, "No limit" if limits[res] is None else f"{limits[res]:,}")
                    for res, label in _LIMIT_ROWS
                ],
                "features": [
                    (label, feat in plan_config.FEATURES[key]) for feat, label in _FEATURE_ROWS
                ],
                "note": _MAX_NOTE if key == plan_config.MAX else "",
            }
        )
    return render(
        request,
        "public/plans.html",
        {"plans": cards, "price_note": plan_config.PRICE_NOTE},
    )


def changelog(request):
    try:
        releases = load_changelog()
        error = False
    except ChangelogError:
        logger.warning("The changelog could not be loaded.", exc_info=True)
        releases = []
        error = True
    return render(
        request,
        "public/changelog.html",
        {"releases": releases, "current_version": settings.APP_VERSION, "error": error},
    )
