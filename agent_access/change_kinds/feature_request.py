"""The feature_request change kind: a request that changes nothing on the site."""

from __future__ import annotations

from agent_access.mcp.limits import MAX_TEXT

from ..models import ProposedChange
from . import register
from .base import ChangeInvalid, ChangeKind, DiffRow

MAX_RELATED_TOOL = 100

FIELD_LABELS = {
    "text": "Request",
    "related_change_id": "Related proposal",
    "related_tool": "Related tool",
}


def validate(club, raw: dict) -> dict:
    """Validate raw input and return a cleaned dict.

    - Rejects unknown keys
    - text: required, stripped, MAX_TEXT max
    - related_change_id: optional int; must be a ProposedChange in this club
    - related_tool: optional free text, MAX_RELATED_TOOL max (not checked against the registry)
    """
    unknown = set(raw.keys()) - {"text", "related_change_id", "related_tool"}
    if unknown:
        raise ChangeInvalid(
            f"Unknown fields: {', '.join(sorted(unknown))}",
            errors={key: f"Unknown field: {key}." for key in sorted(unknown)},
        )

    text = (raw.get("text") or "").strip()
    if not text:
        raise ChangeInvalid("text is required.", errors={"text": "text is required."})
    if len(text) > MAX_TEXT:
        raise ChangeInvalid(
            f"text must be at most {MAX_TEXT} characters.",
            errors={"text": f"text must be at most {MAX_TEXT} characters."},
        )

    cleaned: dict = {"text": text}

    related_change_id = raw.get("related_change_id")
    if related_change_id is not None:
        try:
            related_change_id = int(related_change_id)
        except (TypeError, ValueError) as exc:
            raise ChangeInvalid(
                "related_change_id must be a whole number.",
                errors={"related_change_id": "related_change_id must be a whole number."},
            ) from exc
        try:
            ProposedChange.objects.for_club(club).get(pk=related_change_id)
        except ProposedChange.DoesNotExist as exc:
            raise ChangeInvalid(
                f"No proposal with id {related_change_id} in this club.",
                errors={
                    "related_change_id": f"No proposal with id {related_change_id} in this club."
                },
            ) from exc
        cleaned["related_change_id"] = related_change_id

    related_tool = (raw.get("related_tool") or "").strip()
    if len(related_tool) > MAX_RELATED_TOOL:
        raise ChangeInvalid(
            f"related_tool must be at most {MAX_RELATED_TOOL} characters.",
            errors={"related_tool": f"related_tool must be at most {MAX_RELATED_TOOL} characters."},
        )
    cleaned["related_tool"] = related_tool

    return cleaned


def snapshot(club, cleaned: dict) -> dict:
    """No site data to snapshot for a request."""
    return {}


def apply(change, actor):
    """Mark the request handled. Writes no site data. Returns None (no target)."""
    change.applied = {"handled": True}
    return None


def undo(change, actor) -> None:
    """Undo is allowed on an approved request and touches nothing."""
    return None


def diff(change) -> list[DiffRow]:
    """Diff rows: what was requested, its links, and that nothing changes on approve."""
    payload = change.effective_payload or {}
    return [
        DiffRow(label="Request", before="", after=_fmt(payload.get("text", ""))),
        DiffRow(
            label="Related proposal",
            before="",
            after=_fmt(payload.get("related_change_id")),
        ),
        DiffRow(label="Related tool", before="", after=_fmt(payload.get("related_tool", ""))),
        DiffRow(
            label="On approve",
            before="",
            after="Marked handled; nothing on the site changes.",
        ),
    ]


def _fmt(value):
    if value is None or value == "":
        return "—"
    return str(value)


feature_request = ChangeKind(
    key="feature_request",
    label="Feature request",
    validate=validate,
    snapshot=snapshot,
    apply=apply,
    undo=undo,
    diff=diff,
)

# Register this kind
register(feature_request)
