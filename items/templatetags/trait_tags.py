"""Template tag that shows item traits as colored pills (U322)."""

from django import template

from items.traits import default_color, parse_traits

register = template.Library()


@register.inclusion_tag("components/trait_pills.html", takes_context=True)
def trait_pills(context, value, limit=None):
    """Render ``value`` as one pill per trait; ``limit`` adds "+N more" text."""

    names = parse_traits(value)
    more = 0
    if isinstance(limit, int) and limit > 0 and len(names) > limit:
        more = len(names) - limit
        names = names[:limit]
    return {"traits": [{"name": n, "color": default_color(n)} for n in names], "more": more}


def _tag_row(tag):
    if isinstance(tag, dict):
        name = tag["name"]
        color = tag.get("color") or default_color(name)
        label = f"{name} (new)" if tag.get("new") else name
        return {"name": label, "color": color}
    return {"name": tag.name, "color": tag.pill_color}


@register.inclusion_tag("components/trait_pills.html")
def tag_pills(tags, limit=None):
    """Render item tags as pills, in the caller's order (U361).

    ``tags`` is one ``ItemTag``, an iterable of them, or an iterable of dicts with
    ``name``, optional ``color`` and optional ``new``. Callers prefetch the tags.
    """

    if tags is None:
        rows = []
    elif hasattr(tags, "pill_color"):
        rows = [_tag_row(tags)]
    else:
        rows = [_tag_row(t) for t in tags]
    more = 0
    if isinstance(limit, int) and limit > 0 and len(rows) > limit:
        more = len(rows) - limit
        rows = rows[:limit]
    return {"traits": rows, "more": more, "label": "Tags"}
