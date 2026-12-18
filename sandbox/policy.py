"""Allowlist for demo mode. A visitor reaches only the player pages listed here."""

ANONYMOUS_NAMES = frozenset(
    {"sandbox:landing", "sandbox:start", "sandbox:end", "sandbox:room", "healthz", "favicon"}
)
VISITOR_NAMESPACES = frozenset(
    {
        "characters",
        "player_items",
        "items",
        "shops",
        "ledger",
        "quests",
        "downtime",
        "wishlist",
        "pets",
        "starting_equipment",
        "sandbox",
    }
)
VISITOR_NAMES = frozenset(
    {
        "club_home",
        "home",
        "logout",
        "about",
        "changelog",
        "accounts:player_dashboard",
        "accounts:dashboard_partial",
        "accounts:quick_action_sell_junk",
        "accounts:quick_action_buy_potions",
        "accounts:dashboard_downtime_spend",
        "accounts:dashboard_quest_turnin",
        "accounts:character_preview",
        "accounts:consumable_consume_partial",
    }
)
BLOCKED_NAME_WORDS = frozenset(
    {
        "print",
        "export",
        "feed",
        "ics",
        "agent",
        "mcp",
        "oauth",
        "admin",
        "feedback",
        "newsletter",
        "password",
        "token",
        "csv",
        "login",
        "email",
        "preferences",
        "message",
        "stock_request",
        "whitelist",
        "settings",
        "roles",
        "site_",
    }
)


def is_allowed(resolver_match, has_sandbox):
    if resolver_match is None:
        return False
    name = resolver_match.view_name or ""
    if any(word in name for word in BLOCKED_NAME_WORDS):
        return False
    if name in ANONYMOUS_NAMES:
        return True
    if has_sandbox:
        if name in VISITOR_NAMES:
            return True
        namespaces = resolver_match.namespaces or []
        return bool(namespaces) and namespaces[0] in VISITOR_NAMESPACES
    return False


def club_matches(resolver_match, sandbox):
    """A URL that names a club may only name the visitor's own club."""
    slug = (resolver_match.kwargs or {}).get("club_slug")
    if slug is None:
        return True
    return sandbox is not None and slug == sandbox.club.slug
