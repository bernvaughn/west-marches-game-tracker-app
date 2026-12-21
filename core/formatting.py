"""Shared text for signed numbers."""

DASH = "—"
MINUS = "−"


def format_modifier(mod):
    """Return "+n" or "−n" (true minus sign). None gives a dash."""
    if mod is None:
        return DASH
    return f"+{mod}" if mod >= 0 else f"{MINUS}{-mod}"
