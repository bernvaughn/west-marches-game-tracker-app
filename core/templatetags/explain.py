"""The ``{% explain "ac" %}`` tag: a small "?" button with a one-sentence bubble."""

import uuid

from django import template
from django.conf import settings
from django.template.loader import render_to_string

from core.stat_help import STAT_HELP

register = template.Library()


@register.simple_tag
def explain(key):
    """Render the explain control for ``key``. Unknown key: raise in DEBUG, else nothing."""
    if key not in STAT_HELP:
        if settings.DEBUG:
            raise template.TemplateSyntaxError(f"explain: unknown stat key {key!r}")
        return ""
    label, sentence = STAT_HELP[key]
    return render_to_string(
        "components/explain.html",
        {
            "key": key,
            "label": label,
            "sentence": sentence,
            "bubble_id": f"wm-explain-{key}-{uuid.uuid4().hex[:8]}",
        },
    )


@register.simple_tag
def explain_note(label, sources):
    """Render an explain control that says which sources give the proficiency in ``label``."""
    return render_to_string(
        "components/explain.html",
        {
            "key": "note",
            "label": label,
            "question": f"Where does the {label} save proficiency come from?",
            "sentence": f"Proficient from {sources}.",
            "bubble_id": f"wm-explain-note-{uuid.uuid4().hex[:8]}",
        },
    )
