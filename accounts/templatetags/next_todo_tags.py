from django import template
from django.utils import timezone

from accounts.dashboard_ready import build_ready, describe_row
from player_characters import life

register = template.Library()


@register.inclusion_tag("components/next_todo.html", takes_context=True)
def next_todo(context, character, skip=""):
    """Show the first undone to-do row to the character's owner."""
    request = context.get("request")
    membership = getattr(request, "membership", None)
    if (
        character is None
        or membership is None
        or character.owner_id != membership.pk
        or not life.can_act(character)
    ):
        return {"show": False}
    ready = build_ready(request, request.club, character, membership, timezone.now())
    rows = [r for r in ready["rows"] if not r["done"] and r["key"] != skip]
    row = rows[0] if rows else describe_row(character, membership)
    return {"show": True, "row": row, "character": character}
