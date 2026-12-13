"""Pre-issue content builder (stub)."""

from .document import empty_document


def build(issue):
    """Return the empty pre document for the issue (no sections yet)."""
    return empty_document(issue, "pre")
