"""Small number-parsing helpers shared by views and services."""


def int_or(value, default=None):
    """Return int(value), or default when value is not a whole number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
