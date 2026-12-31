"""Template tags for character-related functionality."""

import logging
import re

from django import template
from django.template.loader import render_to_string
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .. import appearance, portraits, sheet_tabs
from ..selector_context import all_characters_selector_context, character_selector_context
from ..sheet_sections import get_sheet_sections

_NAMED_SECTION = re.compile(r"<section\b[^>]*\saria-label(ledby)?=")

logger = logging.getLogger(__name__)

register = template.Library()


@register.filter
def portrait_key(value):
    return portraits.canonical(value)


@register.filter
def appearance_line(character):
    """Join the height and weight that are set, e.g. "5 ft 2 in · 150 lb"."""
    parts = (
        appearance.format_height(character.height_in),
        appearance.format_weight(character.weight_lb),
    )
    return " · ".join(part for part in parts if part)


@register.filter
def selector_context(characters):
    """Convert a queryset/list of characters to list of (character, context) tuples."""
    if hasattr(characters, "__iter__") and not isinstance(characters, (str, dict)):
        return [(c, character_selector_context(c)) for c in characters]
    return [(characters, character_selector_context(characters))]


@register.filter
def character_summary(character):
    """Return the selector context dict for a single character."""
    return character_selector_context(character)


@register.simple_tag
def selected_summary(chars_ctx, character):
    """Return the selector context for ``character`` from the page's list.

    Reuses the context already built for the request (so coins, junk and
    downtime are worked out once) instead of calculating them a second time.
    Falls back to a standalone context when the character is not in the list.
    """
    pk = getattr(character, "pk", None)
    if pk is None:
        # A view may reuse the name ``selected_character`` for a filter value.
        return {}
    for c, ctx in chars_ctx:
        if c.pk == pk:
            return ctx
    return character_selector_context(character)


@register.simple_tag(takes_context=True)
def all_selector_context(context):
    """Return list of (character, context) for all owned characters in current club."""
    request = context["request"]
    return all_characters_selector_context(request)


@register.filter
def get_item(dictionary, key):
    """Get an item from a dictionary-like object (e.g., request.POST)."""
    if hasattr(dictionary, "get"):
        return dictionary.get(key)
    try:
        return dictionary[key]
    except (KeyError, TypeError):
        return None


def _visible_sheet_sections(context, request, character):
    """Share section data across tags in the page template's render scope.

    Django opens a separate render scope for each template include, and a lookup
    reads only the top scope. The cache lives in the page-level scope, so the tab
    partials of the sheet share one build.
    """
    given = context.get("sheet_section_list")
    if given is not None:
        return given
    cache_key = (_visible_sheet_sections, request, character.pk)
    page_scope = context.render_context.dicts[0]
    if cache_key not in page_scope:
        page_scope[cache_key] = get_sheet_sections(request, character)
    return page_scope[cache_key]


@register.simple_tag(takes_context=True)
def sheet_tab_list(context):
    """Build the tab links from the current character's visible sections."""
    request = context.get("request")
    character = context.get("character")
    if request is None or character is None:
        return []

    given = context.get("sheet_tabs")
    if given is not None:
        return given
    sections = _visible_sheet_sections(context, request, character)
    return sheet_tabs.sheet_tab_list(request, (section["key"] for section in sections))


@register.simple_tag(takes_context=True)
def sheet_sections(context, tab=None):
    """Render all registered sheet sections or only those assigned to a tab.

    Each section is wrapped in a ``<section>`` with ``no-print`` so it
    appears on screen but not in the printed sheet. Sections whose
    ``visible_fn`` is false, whose ``context_fn`` returns ``None``, or
    whose template fails to render are skipped (logged). The tag returns
    an empty string when no sections are registered or when
    ``request``/``character`` are missing from the context.
    """
    request = context.get("request")
    character = context.get("character")
    club = context.get("club")

    if request is None or character is None:
        return ""

    rendered = []
    for section in _visible_sheet_sections(context, request, character):
        if tab is not None and sheet_tabs.tab_for_section(section["key"]) != tab:
            continue

        # Build context for the section template
        section_ctx = {
            **section["context"],
            "request": request,
            "character": character,
            "club": club,
        }
        try:
            html = render_to_string(
                section["template"],
                section_ctx,
                request=request,
            )
        except Exception:
            # Log and skip a broken template; do not break the sheet.
            logger.exception("Template render failed for sheet section %r", section["key"])
            continue

        # Wrap in a section with no-print and data attribute
        # Name the wrapper only when the section inside has no name of its own.
        label = ""
        if not _NAMED_SECTION.search(html):
            label = format_html(' aria-label="{}"', section["key"].replace("_", " ").title())
        wrapper = format_html(
            '<section class="wm-sheet-box wm-sheet-full no-print wm-sheet-extra" '
            'data-sheet-section="{}"{}>{}</section>',
            section["key"],
            label,
            mark_safe(html),
        )
        rendered.append(wrapper)

    return mark_safe("".join(rendered))
