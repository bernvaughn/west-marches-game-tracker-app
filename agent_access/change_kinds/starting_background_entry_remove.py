"""Remove starting background entry change kind (stub)."""

from . import register
from .base import ChangeInvalid, ChangeKind, ChangeNotUndoable, DiffRow

KIND_KEY = "starting_background_entry_remove"
LABEL = "Remove starting background entry"


def _not_built_yet(*args, **kwargs):
    raise ChangeInvalid(f"{LABEL} is not built yet.")


def preview(change):
    """Preview for starting_background_entry_remove - returns the shared template."""
    from .starting_common import review_context

    ctx = review_context(change, [], [])
    return ("agent_access/changes/preview/starting_equipment.html", ctx)


def summary(change):
    """Summary for starting_background_entry_remove."""
    payload = change.effective_payload or {}
    return f"{LABEL}: {payload.get('template_name', 'unknown template')}"


kind = ChangeKind(
    key=KIND_KEY,
    label=LABEL,
    validate=_not_built_yet,
    snapshot=_not_built_yet,
    apply=_not_built_yet,
    undo=_not_built_yet,
    diff=lambda change: [],
)

register(kind)
