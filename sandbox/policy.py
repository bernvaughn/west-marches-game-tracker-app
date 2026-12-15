"""First allowlist for demo mode. The lockdown child refines it."""

ANONYMOUS_NAMES = frozenset(
    {"sandbox:landing", "sandbox:start", "sandbox:end", "healthz", "favicon"}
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
    }
)
VISITOR_NAMES = frozenset({"club_home", "home", "logout"})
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
